"""A scripted teaching client and explicitly selected live service clients."""

import base64
import json
import os
import time
from pathlib import Path

import httpx
from huggingface_hub import InferenceClient
from pydantic import BaseModel, ValidationError

from .acquisition import FetchBudgetExceeded, SourceFetchError, classify_failure
from .context import artifacts_from_messages
from .models import EvidenceSet, ResearchPlan, RunManifest
from .sources import fetch_public
from .storage import PipelineError, canonical, digest, read_json, scrub, write_json


class RetryableError(PipelineError):
    pass


class ModelContentError(PipelineError):
    pass


class CacheMiss(PipelineError):
    pass


def strict_schema(value: dict) -> dict:
    """Strict providers require every object property to be declared as required."""
    value = {key: item for key, item in value.items() if key != "default"}
    for key, item in list(value.items()):
        if isinstance(item, dict):
            value[key] = strict_schema(item)
        elif isinstance(item, list):
            value[key] = [strict_schema(entry) if isinstance(entry, dict) else entry for entry in item]
    if value.get("type") == "object" and "properties" in value:
        value["required"] = list(value["properties"])
        value["additionalProperties"] = False
    return value


def source_id(location: str) -> str:
    return "S" + digest(location)[:12]


class FixtureClient:
    def __init__(self, path: Path):
        self.fixture = read_json(path)

    def search(self, request: dict) -> dict:
        # A reviewer's own follow-up search finds the fixture's follow-up source. The planned
        # queries and the coverage searches (which start with the question) find the others.
        query = request["parameters"]["q"]
        follow_up = query not in self.fixture["queries"] and not query.startswith(self.fixture["question"])
        sources = self.fixture.get("follow_up_sources", []) if follow_up else []
        return {"organic_results": [
            {"title": source["title"], "link": source["url"],
             "snippet": f"Synthetic discovery metadata for {source['title']}; not evidence."}
            for source in sources or self.fixture["sources"]
        ]}

    def fetch(self, request: dict) -> dict:
        for source in [*self.fixture["sources"], *self.fixture.get("follow_up_sources", [])]:
            if source["url"] == request["url"]:
                return {
                    "url": source["url"], "content_type": "text/markdown",
                    "body": base64.b64encode("\n\n".join(source["paragraphs"]).encode()).decode(),
                    "retrieved_at": "2026-11-23T00:00:00+00:00",
                }
        raise PipelineError("The scripted fixture has no response for this URL.")

    def model(self, request: dict) -> dict:
        artifacts = artifacts_from_messages(request["messages"])
        stage = request["stage"]
        if stage == "01_scope":
            brief = artifacts["brief.json"]
            if brief["question"] != self.fixture["question"]:
                raise PipelineError("The scripted fixture supports only its original question.")
            result = ResearchPlan(
                question=brief["question"], subquestions=self.fixture["subquestions"],
                queries=self.fixture["queries"],
                selection_criteria=["Prefer primary sources in live research", "Expose limitations"],
            ).model_dump()
        elif stage == "04_evidence":
            groups = artifacts["04_evidence/passages.json"]["sources"]
            items = []
            facts = [(self.fixture["sources"], fact) for fact in self.fixture["facts"]] + [
                (self.fixture.get("follow_up_sources", []), fact)
                for fact in self.fixture.get("follow_up_facts", [])]
            for sources, fact in facts:
                source = sources[fact["source"]]
                quote = source["paragraphs"][fact["paragraph"]]
                group = next((group for group in groups if group["source_id"] == source_id(source["url"])), None)
                passage = next((pid for pid, text in (group or {}).get("passages", []) if quote in text), None)
                if passage:
                    # A quote from a source a follow-up search found answers that follow-up.
                    items.append({
                        "passage_id": passage, "title": fact["title"], "claim": fact["claim"],
                        "kind": fact["kind"],
                        "explanation": "Scripted teaching interpretation; requires human review.",
                        "answers": group.get("found_for", []),
                    })
            # A source the reviewer picked contributes its first passage if no fact used it, unless
            # Read found its text off topic.
            owner = {pid: group["source_id"] for group in groups for pid, _ in group["passages"]}
            used = {owner[item["passage_id"]] for item in items} | {
                item["source_id"] for item in artifacts["04_evidence/previous_evidence.json"]["items"]}
            for group in groups:
                if (group["reviewer_pick"] and group["quality"] != "off_topic"
                        and group["source_id"] not in used):
                    items.append({
                        "passage_id": group["passages"][0][0], "kind": "supported",
                        "title": "A synthetic teaching passage from a source the reviewer picked",
                        "claim": "A source the reviewer picked adds this synthetic teaching passage.",
                        "explanation": "Scripted teaching interpretation; requires human review.",
                        "answers": group.get("found_for", []),
                    })
            result = {"new_items": items, "gaps": self.fixture["gaps"], "followup_queries": []}
        elif stage == "05_draft":
            evidence = EvidenceSet.model_validate(artifacts["04_evidence/evidence.json"])
            plan = ResearchPlan.model_validate(artifacts["01_scope/plan.json"])
            result = {
                "title": plan.question,
                "main_claim": {"text": "The selected synthetic teaching evidence illustrates: " +
                               evidence.items[0].claim,
                               "evidence_ids": [evidence.items[0].id]},
                "supporting_paragraphs": [
                    {"heading": f"Teaching finding {item.id}",
                     "text": f"{item.kind.capitalize()}: {item.claim} {item.explanation}",
                     "evidence_ids": [item.id]} for item in evidence.items
                ],
                "conclusion": {"text": "This scripted example illustrates a qualified synthesis: " +
                               evidence.items[0].claim +
                               " It does not establish fresh research findings.",
                               "evidence_ids": [evidence.items[0].id]},
                "disagreements": [
                    {"text": item.claim, "evidence_ids": [item.id]}
                    for item in evidence.items if item.kind == "conflict"
                ],
                "limitations": self.fixture["gaps"] +
                    ["Synthetic teaching sources only; no model has evaluated semantic support."],
            }
        elif stage == "06_verify":
            result = {
                "summary": "Scripted review only; no model has evaluated semantic support.",
                "issues": [{"severity": "warning", "description":
                            "Synthetic fixture: semantic quality and live integrations are unverified.",
                            "evidence_ids": []}],
            }
        else:
            raise PipelineError("Unknown scripted model stage.")
        return {"content": json.dumps(result), "usage": {}, "model": "scripted-fixture-v1"}


class LiveClient:
    def __init__(self, manifest: RunManifest):
        self.settings = manifest.settings
        if not os.environ.get("HF_TOKEN") or not os.environ.get("SERPAPI_API_KEY"):
            raise PipelineError("Live mode requires HF_TOKEN and SERPAPI_API_KEY environment variables.")
        self.inference = InferenceClient(
            provider=self.settings.provider, api_key=os.environ["HF_TOKEN"], timeout=60
        )

    def search(self, request: dict) -> dict:
        try:
            with httpx.Client(timeout=30, trust_env=False) as client:
                response = client.get("https://serpapi.com/search.json", params={
                    **request["parameters"], "api_key": os.environ["SERPAPI_API_KEY"],
                })
            if response.status_code == 429 or response.status_code >= 500:
                raise RetryableError(f"SerpApi returned HTTP {response.status_code}; retry later.")
            if response.status_code != 200:
                raise PipelineError(f"SerpApi returned HTTP {response.status_code}; check credentials/quota.")
            result = response.json()
            if "error" in result:
                raise PipelineError("SerpApi reported an error; check your account and query.")
            if not isinstance(result.get("organic_results", []), list):
                raise PipelineError("SerpApi returned an unexpected result format.")
            return scrub(result)
        except (httpx.TransportError, ValueError) as exc:
            raise RetryableError("SerpApi connection failed or returned invalid JSON.") from exc

    def fetch(self, request: dict) -> dict:
        return fetch_public(request["url"], request["max_bytes"])

    def model(self, request: dict) -> dict:
        try:
            result = self.inference.chat_completion(
                model=request["model"], messages=request["messages"],
                response_format={"type": "json_schema", "json_schema": {
                    "name": request["schema_name"], "schema": request["schema"], "strict": True,
                }},
                max_tokens=request["max_tokens"], temperature=request["temperature"],
            )
            return {
                "content": result.choices[0].message.content or "",
                "usage": dict(result.usage) if result.usage else {},
                "model": result.model,
            }
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in {429, 500, 502, 503, 504} or isinstance(exc, (TimeoutError, httpx.TransportError)):
                raise RetryableError("Hugging Face is temporarily unavailable or rate limited.") from exc
            raise PipelineError(
                "Hugging Face call failed. Check token permissions, credits, model/provider "
                "availability, and JSON-schema support. No fallback model was selected."
            ) from exc


class Recorder:
    """Content-addressed requests. Replay has no network or fixture fallback."""

    def __init__(self, run: Path, manifest: RunManifest, persist, client=None):
        self.run, self.manifest, self.persist, self.client = run, manifest, persist, client

    def call(self, kind: str, request: dict) -> dict:
        request = scrub(request)
        key = digest(canonical({"kind": kind, "request": request}))
        path = self.run / "recordings" / f"{key}.json"
        if path.exists():
            saved = read_json(path)
            if saved["request"] != request or saved["kind"] != kind or (
                digest(canonical(saved["response"])) != saved["response_sha256"]
            ):
                raise PipelineError("A recording failed its integrity check.")
            terminal_fetch = (kind == "fetch" and not saved["response"]["ok"] and
                              not saved["response"].get("retryable", False))
            if saved["response"]["ok"] or self.manifest.mode == "replay" or terminal_fetch:
                if self.manifest.mode == "replay":
                    field = f"{kind}_requests"
                    previous = self.manifest.replay_budget.get(field, 0)
                    self.manifest.replay_budget[field] = max(previous, saved.get("request_count", 0))
                self.manifest.usage.cache_hits += 1
                self.persist()
                return self.unpack(saved["response"])
        if self.manifest.mode == "replay":
            field = {"model": "model_requests", "search": "search_requests", "fetch": "fetch_requests"}[kind]
            if self.manifest.replay_budget.get(field, 0) >= getattr(self.manifest.settings.limits, field):
                if kind == "fetch":
                    raise FetchBudgetExceeded("The download-attempt budget is exhausted; the run is saved.")
                raise PipelineError(f"The {kind} request limit is exhausted; the run is saved.")
            raise CacheMiss(f"Strict replay cache miss for {kind}: {key[:12]}. No external call made.")
        usage, limits = self.manifest.usage, self.manifest.settings.limits
        field = {"model": "model_requests", "search": "search_requests", "fetch": "fetch_requests"}[kind]
        if getattr(usage, field) >= getattr(limits, field):
            if kind == "fetch":
                raise FetchBudgetExceeded("The download-attempt budget is exhausted; the run is saved.")
            raise PipelineError(f"The {kind} request limit is exhausted; the run is saved.")
        setattr(usage, field, getattr(usage, field) + 1)
        if self.manifest.mode == "live":
            usage.external_requests += 1
        self.persist()  # Count an attempt before crossing the network boundary.
        try:
            data = scrub(getattr(self.client, kind)(request))
            response = {"ok": True, "data": data}
        except PipelineError as exc:
            from .storage import safe_error
            response = {"ok": False, "error": safe_error(exc), "retryable": isinstance(exc, RetryableError)}
            if isinstance(exc, SourceFetchError):
                response.update(error_type="source", status=exc.status, failure_kind=exc.kind,
                                retryable=exc.retryable, retry_after=exc.retry_after)
        write_json(path, {"kind": kind, "request": request, "response": response,
                          "request_count": getattr(usage, field),
                          "response_sha256": digest(canonical(response))})
        result = self.unpack(response)
        if kind == "model":
            usage.prompt_tokens += result.get("usage", {}).get("prompt_tokens", 0) or 0
            usage.completion_tokens += result.get("usage", {}).get("completion_tokens", 0) or 0
            if self.manifest.mode == "live":
                self.manifest.live_integrations["hugging_face"] = "responded; schema validation pending"
        elif kind == "search" and self.manifest.mode == "live":
            self.manifest.live_integrations["serpapi"] = "verified by successful live search"
        self.persist()
        return result

    @staticmethod
    def unpack(response: dict) -> dict:
        if response["ok"]:
            return response["data"]
        if response.get("error_type") == "source":
            raise SourceFetchError(response["error"], status=response.get("status"),
                                   kind=response.get("failure_kind", "temporary"),
                                   retryable=response.get("retryable", False),
                                   retry_after=response.get("retry_after"))
        error = RetryableError if response.get("retryable") else PipelineError
        raise error(response["error"])

    def model(self, stage: str, messages: list[dict], schema: type[BaseModel], validator=None,
              max_tokens: int | None = None, retry_hint: str = "") -> BaseModel:
        """Two attempts. A rejected reply's retry names the problems, then restates retry_hint."""
        settings = self.manifest.settings
        for attempt in range(2):
            request = {
                "stage": stage, "model": settings.model, "provider": settings.provider,
                "messages": messages, "schema_name": schema.__name__,
                "schema": strict_schema(schema.model_json_schema()), "temperature": settings.temperature,
                "max_tokens": max_tokens or settings.limits.max_output_tokens, "attempt": attempt,
            }
            try:
                result = self.call("model", request)
                parsed = schema.model_validate_json(result["content"])
                problems = validator(parsed) if validator else []
                if problems:
                    raise ModelContentError("; ".join(problems))
                if self.manifest.mode == "live":
                    self.manifest.live_integrations["hugging_face"] = "verified by live structured response"
                    self.persist()
                return parsed
            except (ValidationError, RetryableError, ModelContentError) as exc:
                if attempt == 1:
                    detail = (exc.errors(include_input=False, include_url=False)
                              if isinstance(exc, ValidationError) else str(exc))
                    raise PipelineError("Model output remained invalid or unavailable after two attempts: "
                                        + json.dumps(detail, default=str)[:1000]) from exc
                if isinstance(exc, (ValidationError, ModelContentError)):
                    detail = (exc.errors(include_input=False, include_url=False)
                              if isinstance(exc, ValidationError) else str(exc))
                    messages = [*messages, {"role": "user", "content":
                        "The previous response failed schema validation. Return valid JSON matching "
                        f"the requested schema. Validation errors: {json.dumps(detail, default=str)}"
                        + (f" {retry_hint}" if retry_hint else "")}]
        raise AssertionError("unreachable")

    def search(self, query: str) -> dict:
        for attempt in range(2):
            try:
                return self.call("search", {"parameters": {
                    "engine": "google", "q": query, "hl": "en", "gl": "us",
                }, "attempt": attempt})
            except RetryableError:
                if attempt == 1:
                    raise
        raise AssertionError("unreachable")

    def fetch(self, url: str) -> dict:
        for attempt in range(2):
            request = {"url": url, "max_bytes": self.manifest.settings.limits.download_bytes}
            if attempt:
                request["attempt"] = attempt
            try:
                return self.call("fetch", request)
            except SourceFetchError as exc:
                wait = exc.retry_after if exc.retry_after is not None else 1
                if (not exc.retryable or attempt == 1 or
                        wait > self.manifest.settings.limits.retry_wait_seconds or
                        self.manifest.usage.fetch_requests >= self.manifest.settings.limits.fetch_requests
                        and self.manifest.mode != "replay"):
                    raise
                if self.manifest.mode == "live" and wait:
                    time.sleep(wait)
            except PipelineError as exc:
                # Old imported recordings retain their original error text.
                status, kind, code = classify_failure(exc)
                if status in {"unavailable", "unsupported"}:
                    raise SourceFetchError(str(exc), status=code, kind=kind) from exc
                raise
        raise AssertionError("unreachable")
