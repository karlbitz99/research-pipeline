"""Loopback-only dashboard for the existing research runtime.

Start: uv run --env-file .env --no-editable python dashboard/server.py
This module lives outside the runtime package so UI changes do not invalidate replay.
"""

import argparse
import base64
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, unquote, urlsplit

from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from research_pipeline.compat import is_legacy, pinned_version
from research_pipeline.engine import (
    Runtime,
    derive_run,
    make_run,
    replay,
    rerun,
    run_lock,
    stage_name,
)
from research_pipeline.models import (
    BASE_QUESTIONS,
    SCALED_STAGES,
    STAGES,
    CoverageAssessment,
    Documents,
    EvidenceSet,
    ResearchBrief,
    RunManifest,
    Settings,
    SourceInventory,
    output_token_budget,
)
from research_pipeline.storage import (
    PipelineError,
    canonical,
    digest,
    read_json,
    read_record,
    safe_error,
    scrub,
    within,
    write_json,
    write_text,
)
from research_pipeline.validation import CITATION, citation_issues, evidence_issues

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/relay.js": ("relay.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/icon.png": ("icon.png", "image/png"),
}
# One exact name for --allow-host, as a browser sends it in the Host header: a DNS name with
# an optional port. Wildcards, schemes, paths, and user info cannot match.
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
ALLOWED_HOST = re.compile(rf"(?P<name>{LABEL}(?:\.{LABEL})*)(?::(?P<port>[1-9][0-9]{{0,4}}))?")
META = [
    ("Scope", "Define the question", "Turn your question into a plan: smaller questions and what to search for.", "Model"),
    ("Discover", "Find relevant sources", "Search the web, drop duplicates, and choose the sources to read.", "Search + code"),
    ("Read", "Extract source text", "Download each source and save its readable text.", "Code"),
    ("Evidence", "Connect claims to sources", "Pick exact quotes, say what each shows, and note what is missing.", "Model"),
    ("Draft", "Build the report", "Write the report from the approved quotes, citing each one.", "Model"),
    ("Verify", "Check the support", "Match every citation to its saved quote, then get the model's advice.", "Code + model"),
]
CANONICAL = {
    "01_scope": ["plan.json"], "02_discover": ["sources.json"],
    "03_read": ["sources.json", "coverage.json"], "04_evidence": ["evidence.json"],
    "05_draft": ["draft.md"], "06_verify": ["audit.json"],
}
SAFE_ROOT_FILES = {"brief.json", "manifest.json", "report.md", "report.reviewed.md", "sources.md", "usage.json", "traceability.json"}
REVISION_INPUTS = ("report.md", "04_evidence/evidence.json", "03_read/documents.json",
                   "03_read/sources.json", "06_verify/audit.json")
SAFE_FOLDERS = {*STAGES, "recordings", "factory", "reviews"}
SHORT_SOURCE_CHARS = 1500
COVERAGE = "03_read/coverage.json"  # Holds the reviewer's coverage decision, not an edit.
# The stages that send their frozen context to a model. Discover and Read are Python only.
MODEL_STAGES = {"01_scope", "04_evidence", "05_draft", "06_verify"}
INPUT_ROW = re.compile(r"\|\s*(reference|working|mechanical)\s*\|\s*`?([^|`]+?)`?\s*\|\s*([^|]*?)\s*\|\s*")
# Removed runs wait here. RUN_ID cannot name it, and listings only look one level down.
TRASH = ".trash"
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")
# Keys typed into the iPhone app, by request field and environment variable.
CREDENTIALS = {"hugging_face": "HF_TOKEN", "serpapi": "SERPAPI_API_KEY"}
KEY_TEXT = re.compile(r"[\x21-\x7e]{8,512}")  # One line of visible ASCII, no spaces.
SHARE_NAME = r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,179}$"  # A file name, never a path.
# Saved calls start with their kind and end with their request number. Downloads can be
# megabytes, so only those two ends are read for them.
RECORDED_KIND = re.compile(rb'"kind":\s*"(model|search|fetch)"')
RECORDED_COUNT = re.compile(rb'"request_count":\s*(\d+)')
EXECUTION = re.compile(r"(\d+)-(0[1-6]_[a-z]+)\.execution")
KIND_STAGE = {"search": "02_discover", "fetch": "03_read"}


class RequestError(Exception):
    def __init__(self, message: str, status: int = 400):
        self.status = status
        super().__init__(message)


def rejection(detail: str) -> str:
    """The reason saved with a rejected reply: a JSON string of checks, or schema errors.

    A retry message can restate a rule after the JSON, so only the leading value is read.
    """
    try:
        value, _ = json.JSONDecoder().raw_decode(detail.strip())
    except json.JSONDecodeError:
        return detail.strip().strip('"')  # Saved errors are cut at 1,000 characters.
    return value if isinstance(value, str) else "The reply did not match the schema."


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewRun(RequestModel):
    question: str = Field(default="", max_length=4000)
    audience: str = Field(default="A curious reader", min_length=1, max_length=1000)
    mode: Literal["live", "demo"] = "live"
    fixture: Literal["architecture", "urban-trees"] = "architecture"
    guided: bool = True
    max_model_calls: int = Field(default=8, ge=1, le=50)
    max_search_calls: int = Field(default=5, ge=1, le=20)
    max_sources: int = Field(default=8, ge=1, le=50)
    target_sources: int = Field(default=3, ge=1, le=50)
    max_fetch_calls: int = Field(default=8, ge=1, le=200)
    candidate_pool: int = Field(default=10, ge=1, le=200)
    max_output_tokens: int = Field(default=4000, ge=256, le=8000)
    output_token_ceiling: int = Field(default=8000, ge=256, le=16000)
    request_id: str = Field(min_length=8, max_length=100)

    @model_validator(mode="after")
    def valid_question(self):
        self.question = self.question.strip()
        if self.mode == "live" and len(self.question) < 3:
            raise ValueError("Enter a research question of at least three characters.")
        if self.target_sources > min(self.max_sources, self.candidate_pool):
            raise ValueError("The usable-source target cannot exceed the source or candidate cap.")
        if self.output_token_ceiling < self.max_output_tokens:
            raise ValueError("The output-token ceiling cannot be lower than the output tokens per reply.")
        return self


class Action(RequestModel):
    action: Literal["approve", "retry", "rerun", "replay", "pause", "guarded_copy", "reopen_evidence", "restore_evidence"]
    stage: str | None = None
    expected_review: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    max_model_calls: int | None = Field(default=None, ge=1, le=200)
    max_search_calls: int | None = Field(default=None, ge=1, le=100)
    max_output_tokens: int | None = Field(default=None, ge=256, le=8000)
    output_token_ceiling: int | None = Field(default=None, ge=256, le=16000)
    target_sources: int | None = Field(default=None, ge=1, le=50)
    max_sources: int | None = Field(default=None, ge=1, le=50)
    max_fetch_calls: int | None = Field(default=None, ge=1, le=200)
    candidate_pool: int | None = Field(default=None, ge=1, le=200)
    coverage_decision: Literal["find_more", "continue_limited"] | None = None
    coverage_reason: str = Field(default="", max_length=2000)
    expected_coverage: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    expected_evidence: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    follow_up: bool = False

    @model_validator(mode="after")
    def settings_only_on_rerun(self):
        if self.action not in {"rerun", "guarded_copy"} and any(value is not None for value in (
            self.max_model_calls, self.max_search_calls, self.max_output_tokens,
            self.output_token_ceiling, self.target_sources, self.max_sources, self.max_fetch_calls,
            self.candidate_pool,
        )):
            raise ValueError("Limit changes require a stage rerun to preserve replay history.")
        if self.coverage_decision and self.action != "approve":
            raise ValueError("Coverage choices apply only to Read approval.")
        if self.follow_up and self.action != "approve":
            raise ValueError("Follow-up searches start only from Evidence approval.")
        if self.coverage_decision == "continue_limited" and not self.coverage_reason.strip():
            raise ValueError("Explain why continuing with limited coverage is appropriate.")
        if (self.action == "restore_evidence") != (self.expected_evidence is not None):
            raise ValueError("Restoring approved Evidence requires its current candidate hash.")
        return self


class DocumentUpload(RequestModel):
    filename: str = Field(min_length=1, max_length=180)
    content_base64: str = Field(min_length=1, max_length=14_000_000)
    expected_review: str = Field(pattern=r"^[a-f0-9]{64}$")
    options: Action | None = None


class EditArtifact(RequestModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=200000)
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class HistoryChange(RequestModel):
    run_ids: list[str] = Field(min_length=1, max_length=500)


class NativeKeys(RequestModel):
    """Keys to keep in the iPhone Keychain. None leaves a key as it is; "" removes it."""
    hugging_face: str | None = Field(default=None, max_length=512)
    serpapi: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def valid_keys(self):
        for name in CREDENTIALS:
            value = getattr(self, name)
            if value is not None:
                value = value.strip()
                if value and not KEY_TEXT.fullmatch(value):
                    raise ValueError("A key is one line of at least eight letters, digits or "
                                     "symbols, with no spaces.")
                setattr(self, name, value)
        if all(getattr(self, name) is None for name in CREDENTIALS):
            raise ValueError("Enter a key to save, or choose one to remove.")
        return self


class NativeShare(RequestModel):
    title: str = Field(min_length=1, max_length=200)


class NativeFile(RequestModel):
    name: str = Field(pattern=SHARE_NAME, max_length=180)
    content: str = Field(max_length=200000)


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def review_token(manifest: RunManifest) -> str:
    return digest(canonical([manifest.generation, manifest.round, manifest.pending_stage,
                             len(manifest.reviews), manifest.status]))


class Dashboard:
    def __init__(self, root: Path, native=None):
        self.root = root.resolve()
        # Device services from the iPhone app: the Keychain and the share sheet. It is None on
        # the desktop, where keys come from .env and the browser prints and downloads files.
        self.native = native
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research")
        self.jobs: dict[str, dict] = {}
        self.requests: dict[str, tuple[str, dict]] = {}
        self.stopping = threading.Event()
        self.recordings: dict[tuple[str, int, int], dict | None] = {}

    def close(self):
        self.stopping.set()
        with self.lock:
            for job in self.jobs.values():
                job["pause"].set()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def locate(self, run_id: str) -> Path:
        if not RUN_ID.fullmatch(run_id):
            raise RequestError("Invalid run ID.", 404)
        run = within(self.root / "runs", run_id)
        if not (run / "manifest.json").is_file():
            raise RequestError("Run not found.", 404)
        return run

    def manifest(self, run_id: str) -> RunManifest:
        return read_record(self.locate(run_id) / "manifest.json", RunManifest)

    def preferences(self, run: Path) -> dict:
        path = run / "dashboard.json"
        return read_json(path) if path.exists() else {"guided": True}

    def active_job(self, run_id: str) -> dict | None:
        with self.lock:
            return next((job for job in reversed(list(self.jobs.values()))
                         if run_id in {job["run_id"], job["target_run_id"]}
                         and job["status"] in {"queued", "running"}), None)

    @staticmethod
    def public_job(job: dict) -> dict:
        return {key: value for key, value in job.items() if key != "pause"}

    def get_job(self, job_id: str) -> dict:
        with self.lock:
            if job_id not in self.jobs:
                raise RequestError("Job not found.", 404)
            return scrub(self.public_job(self.jobs[job_id]))

    def submit(self, run_id: str, operation) -> dict:
        with self.lock:
            if self.stopping.is_set():
                raise RequestError("The dashboard is shutting down.", 503)
            if self.active_job(run_id):
                raise RequestError("This run already has an active task.", 409)
            if sum(job["status"] in {"queued", "running"} for job in self.jobs.values()) >= 5:
                raise RequestError("The local queue is full. Wait for a task to finish.", 429)
            job_id = secrets.token_hex(12)
            job = {"id": job_id, "run_id": run_id, "status": "queued", "created_at": timestamp(),
                   "finished_at": None, "error": None, "target_run_id": run_id,
                   "pause": threading.Event()}
            self.jobs[job_id] = job

            def work():
                with self.lock:
                    job["status"] = "running"
                try:
                    target = operation(job["pause"])
                    with self.lock:
                        if target:
                            job["target_run_id"] = target
                        job["status"] = "finished"
                except Exception as exc:
                    with self.lock:
                        job["status"], job["error"] = "failed", safe_error(exc)
                finally:
                    with self.lock:
                        job["finished_at"] = timestamp()

            self.pool.submit(work)
            return self.public_job(job)

    def execute(self, run: Path, pause: threading.Event, *, resume=False, retry=False):
        with run_lock(run):
            runtime = Runtime(self.root, run)
            if retry:
                # A queued run may have been saved before the worker ever invoked
                # the graph. Start it with input rather than resuming an absent checkpoint.
                config = {"configurable": {"thread_id":
                          f"{runtime.manifest.run_id}:{runtime.manifest.generation}"}}
                with sqlite3.connect(run / "checkpoints.sqlite") as connection:
                    retry = SqliteSaver(connection).get_tuple(config) is not None
            runtime.execute(resume=resume, retry=retry)
            # Advance one checkpoint at a time. A pause or shutdown stops before
            # approving another stage, after the current request has returned.
            while (runtime.manifest.status == "awaiting_review"
                   and not self.preferences(run).get("guided", True)
                   and not pause.is_set() and not self.stopping.is_set()):
                if not is_legacy(run) and runtime.manifest.pending_stage == "03_read":
                    coverage = read_record(run / "03_read/coverage.json", CoverageAssessment)
                    if not coverage.sufficient and coverage.decision == "pending":
                        break
                runtime.execute(resume=True)
        return run.name

    def start(self, payload: NewRun) -> dict:
        with self.lock:
            signature = digest(canonical(payload.model_dump()))
            if payload.request_id in self.requests:
                previous_signature, result = self.requests[payload.request_id]
                if signature != previous_signature:
                    raise RequestError("The request ID was reused with different content.", 409)
                return result
            if sum(job["status"] in {"queued", "running"} for job in self.jobs.values()) >= 5:
                raise RequestError("The local queue is full. Wait for a task to finish.", 429)
            settings = Settings(
                model=os.environ.get("HF_MODEL_ID", "Qwen/Qwen3-32B:deepinfra"),
                provider=os.environ.get("HF_PROVIDER", "auto"),
            )
            settings.limits.model_requests = payload.max_model_calls
            settings.limits.search_requests = payload.max_search_calls
            settings.limits.sources = payload.max_sources
            settings.limits.target_sources = payload.target_sources
            settings.limits.fetch_requests = payload.max_fetch_calls
            settings.limits.candidate_pool = payload.candidate_pool
            settings.limits.max_output_tokens = payload.max_output_tokens
            settings.limits.output_token_ceiling = payload.output_token_ceiling
            question = payload.question
            fixture = payload.fixture if payload.mode == "demo" else None
            if fixture:
                question = read_json(self.root / "fixtures" / f"{fixture}.json")["question"]
            run = make_run(self.root, ResearchBrief(question=question, audience=payload.audience),
                           payload.mode, settings, fixture=fixture)
            write_json(run / "dashboard.json", {"guided": payload.guided})
            job = self.submit(run.name, lambda pause: self.execute(run, pause))
            result = {"run_id": run.name, "job": job}
            self.requests[payload.request_id] = (signature, result)
            return result

    def act(self, run_id: str, payload: Action) -> dict:
        with self.lock:
            return self._act(run_id, payload)

    def _act(self, run_id: str, payload: Action) -> dict:
        run = self.locate(run_id)
        manifest = self.manifest(run_id)
        if payload.action == "pause":
            with self.lock:
                job = self.active_job(run_id)
                if not job:
                    raise RequestError("No active task to pause.", 409)
                job["pause"].set()
                write_json(run / "dashboard.json", {"guided": True})
                return {"run_id": run_id, "job": self.public_job(job)}
        if self.active_job(run_id):
            raise RequestError("Wait for the current task to finish.", 409)
        if payload.action == "guarded_copy":
            return self.start_copy(run_id, payload)
        if payload.action == "reopen_evidence":
            if payload.expected_review != review_token(manifest):
                raise RequestError("The review gate changed. Reload before reopening Evidence.", 409)
            return {"run_id": run_id, "job": self.submit(
                run_id, lambda pause: self.reopen_evidence(run, payload.expected_review)
            )}
        if payload.action == "restore_evidence":
            if payload.expected_review != review_token(manifest):
                raise RequestError("The review gate changed. Reload before restoring Evidence.", 409)
            return {"run_id": run_id, "job": self.submit(
                run_id, lambda pause: self.restore_evidence(run, payload.expected_review,
                                                          payload.expected_evidence)
            )}
        if payload.action == "approve":
            if manifest.status != "awaiting_review":
                raise RequestError("This run is not waiting for review.", 409)
            if payload.expected_review != review_token(manifest):
                raise RequestError("The review gate changed. Reload and inspect the current handoff.", 409)
            if manifest.pending_stage == "03_read":
                if is_legacy(run):
                    data = self.detail(run_id)
                    if data["source_counts"]["usable"] < data["source_counts"]["target"]:
                        raise RequestError("This legacy run has limited coverage. Create a guarded copy to recover sources or explicitly review coverage with the new runtime.", 409)
                else:
                    with run_lock(run):
                        runtime = Runtime(self.root, run)
                        runtime.validate("03_read")
                        coverage = read_record(run / "03_read/coverage.json", CoverageAssessment)
                        if payload.coverage_decision:
                            if payload.expected_coverage != coverage.assessment_signature:
                                raise RequestError("Source coverage changed; inspect it again before deciding.", 409)
                            runtime.review_coverage(payload.coverage_decision, payload.coverage_reason,
                                                    payload.expected_coverage)
                        runtime.require_coverage_decision()
            elif payload.coverage_decision:
                raise RequestError("Coverage decisions can only be recorded at Read review.")
            if payload.follow_up and not self.can_follow_up(run, manifest):
                raise RequestError("Follow-up searches are not available for this review.", 409)
            if manifest.pending_stage in {"04_evidence", "05_draft"}:
                # Reject bad quotes or report structure before resuming the interrupt. The handoff
                # remains editable and completed generation is never repeated.
                with run_lock(run):
                    runtime = Runtime(self.root, run)
                    runtime.check_upstream(manifest.pending_stage)
                    runtime.validate(manifest.pending_stage)

            def approve(pause):
                if manifest.pending_stage == "04_evidence" and not payload.follow_up:
                    self.skip_follow_up(run, payload.expected_review)
                return self.execute(run, pause, resume=True)
            return {"run_id": run_id, "job": self.submit(run_id, approve)}
        if payload.action == "retry":
            if manifest.status not in {"failed", "running"}:
                raise RequestError("Only a failed or interrupted run can be resumed.", 409)
            return {"run_id": run_id, "job": self.submit(
                run_id, lambda pause: self.execute(run, pause, retry=True)
            )}
        if payload.action == "rerun":
            if not payload.stage:
                raise RequestError("Choose a stage to rerun.")
            stage = stage_name(payload.stage)
            if payload.expected_review and payload.expected_review != review_token(manifest):
                raise RequestError("The run changed. Reload it before rerunning a stage.", 409)
            for value, used in ((payload.max_model_calls, manifest.usage.model_requests),
                                (payload.max_search_calls, manifest.usage.search_requests)):
                if value is not None and value < used:
                    raise RequestError("A request cap cannot be lower than the requests already used.")

            def regenerate(pause):
                with run_lock(run):
                    runtime = Runtime(self.root, run)
                    if runtime.manifest.mode == "replay":
                        raise PipelineError("Replay runs are frozen. Rerun the original run instead.")
                    runtime.check_upstream(stage)
                    previous = runtime.manifest.model_dump(mode="json")
                    generation = runtime.manifest.generation + 1
                    write_json(run / f"history/dashboard-before-{generation}/manifest.json", previous)
                    changes = {key: value for key, value in payload.model_dump().items()
                               if (key.startswith("max_") or key == "output_token_ceiling")
                               and value is not None}
                    write_json(run / f"factory/dashboard-rerun-{generation}.json", {
                        "requested_at": timestamp(), "from_stage": stage, "limits": changes,
                        "previous_settings": previous["settings"],
                    })
                    runtime = rerun(self.root, run, stage,
                                    max_model_calls=payload.max_model_calls,
                                    max_search_calls=payload.max_search_calls,
                                    max_output_tokens=payload.max_output_tokens,
                                    output_token_ceiling=payload.output_token_ceiling,
                                    max_fetch_calls=payload.max_fetch_calls,
                                    max_sources=payload.max_sources, target_sources=payload.target_sources,
                                    candidate_pool=payload.candidate_pool)
                if not self.preferences(run).get("guided", True) and not pause.is_set():
                    return self.execute(run, pause, resume=True)
                return runtime.manifest.run_id

            return {"run_id": run_id, "job": self.submit(run_id, regenerate)}
        if manifest.status != "complete":
            raise RequestError("Replay requires a completed run.", 409)

        def reproduce(pause):
            with run_lock(run):
                runtime = replay(self.root, run)
            return runtime.manifest.run_id

        return {"run_id": run_id, "job": self.submit(run_id, reproduce)}

    def start_copy(self, run_id: str, payload: Action | None = None,
                   document: tuple[str, bytes] | None = None) -> dict:
        source = self.locate(run_id)
        manifest = self.manifest(run_id)
        if self.active_job(run_id):
            raise RequestError("Wait for the current task to finish.", 409)
        if manifest.mode == "replay":
            raise RequestError("Use the original research run to add source material.", 409)
        if payload and payload.expected_review and payload.expected_review != review_token(manifest):
            raise RequestError("The run changed; reopen the copy controls.", 409)
        settings = manifest.settings.model_copy(deep=True)
        defaults = {"sources": 8, "target_sources": 3, "fetch_requests": 8, "candidate_pool": 10}
        for key, value in defaults.items():
            setattr(settings.limits, key, value)
        settings.limits.search_requests = max(5, settings.limits.search_requests)
        settings.limits.max_output_tokens = max(4000, settings.limits.max_output_tokens)
        settings.limits.output_token_ceiling = max(settings.limits.output_token_ceiling,
                                                   settings.limits.max_output_tokens)
        if payload:
            for key, value in (("sources", payload.max_sources), ("target_sources", payload.target_sources),
                               ("fetch_requests", payload.max_fetch_calls), ("candidate_pool", payload.candidate_pool),
                               ("model_requests", payload.max_model_calls), ("search_requests", payload.max_search_calls),
                               ("max_output_tokens", payload.max_output_tokens),
                               ("output_token_ceiling", payload.output_token_ceiling)):
                if value is not None:
                    setattr(settings.limits, key, value)

        def create(pause):
            with run_lock(source):
                run = derive_run(self.root, source, settings, document)
            write_json(run / "dashboard.json", {"guided": True})
            with self.lock:
                job = self.active_job(run_id)
                if job:
                    job["target_run_id"] = run.name
            return self.execute(run, pause)

        return {"run_id": run_id, "job": self.submit(run_id, create)}

    def add_document(self, run_id: str, payload: DocumentUpload) -> dict:
        with self.lock:
            manifest = self.manifest(run_id)
            if payload.expected_review != review_token(manifest):
                raise RequestError("The run changed; select the document again.", 409)
            if (Path(payload.filename).name != payload.filename or "\\" in payload.filename
                    or any(ord(char) < 32 for char in payload.filename)
                    or Path(payload.filename).suffix.lower() not in {".pdf", ".md"}):
                raise RequestError("Choose a PDF or Markdown filename without directory components.")
            try:
                body = base64.b64decode(payload.content_base64, validate=True)
            except ValueError as exc:
                raise RequestError("The document encoding is invalid.") from exc
            if not body or len(body) > min(10_000_000, manifest.settings.limits.download_bytes):
                raise RequestError("The document is empty or exceeds the 10 MB upload limit.", 413)
            if payload.options and payload.options.action != "guarded_copy":
                raise RequestError("Document uploads create a guarded copy.")
            return self.start_copy(run_id, payload.options, document=(payload.filename, body))

    def artifact_path(self, run: Path, relative: str) -> Path:
        parts = Path(relative).parts
        if not parts or Path(relative).is_absolute() or any(part.startswith(".") for part in parts):
            raise RequestError("Artifact not found.", 404)
        if relative not in SAFE_ROOT_FILES and parts[0] not in SAFE_FOLDERS:
            raise RequestError("Artifact not found.", 404)
        path = within(run, relative)
        if path.suffix not in {".json", ".md", ".txt"} or not path.is_file():
            raise RequestError("Artifact not found.", 404)
        return path

    def artifact(self, run_id: str, relative: str) -> dict:
        run = self.locate(run_id)
        path = self.artifact_path(run, relative)
        size = path.stat().st_size
        if size > 5_000_000:
            raise RequestError("Artifact is too large for the browser preview.", 413)
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        limit = 200000
        result = {"path": relative, "content": text[:limit], "sha256": digest(raw),
                  "truncated": len(text) > limit, "size": size,
                  "editable": relative in self.editable(run_id)}
        if relative == "report.md":
            presentation = within(run, "factory/report-presentation.json")
            if presentation.is_file() and presentation.stat().st_size <= 1_000_000:
                try:
                    saved = read_json(presentation)
                except PipelineError:
                    saved = {}
                if not isinstance(saved, dict):
                    saved = {}
                formatted = saved.get("markdown")
                # A reading copy can repair whitespace, never rewrite report content.
                if (saved.get("source_sha256") == result["sha256"]
                        and isinstance(formatted, str) and len(formatted) <= limit
                        and "".join(formatted.split()) == "".join(text.split())):
                    result["presentation"] = {
                        "content": formatted,
                        "note": "Line breaks were formatted for reading. The original Markdown is preserved.",
                    }
            revision = self.report_revision(run)
            if revision:
                result["revision"] = revision
            result["traceability"] = self.report_traceability(run, text)
            if result.get("presentation"):
                result["presentation"]["traceability"] = self.report_traceability(run, formatted)
        return scrub(result)

    def icm(self, run_id: str, stage: str) -> dict:
        """Show what ICM gave one stage: its context layers and its declared inputs.

        A stage that has run shows the bundle frozen on its first attempt, which is what the
        model received. A stage that has not run yet shows the live contract it will freeze.
        """
        if stage not in STAGES:
            raise RequestError("Stage not found.", 404)
        run = self.locate(run_id)
        generation = self.manifest(run_id).generation
        folder = run / "factory" / str(generation)
        rounds = sorted(int(path.name.split("-", 1)[0]) for path in folder.glob(f"*-{stage}.json")
                        if path.name.split("-", 1)[0].isdigit())
        saved, source = None, None
        if rounds:
            relative = f"factory/{generation}/{rounds[-1]}-{stage}.json"
            path = within(run, relative)
            if path.stat().st_size <= 2_000_000:
                try:
                    saved = read_json(path)
                except PipelineError:
                    saved = None
            if (isinstance(saved, dict) and isinstance(saved.get("references"), dict)
                    and all(isinstance(saved.get(key), str) for key in ("identity", "routing", "contract"))):
                source = relative
            else:
                saved = None
        if saved is None:
            try:
                contract = within(self.root / "stages", f"{stage}/CONTEXT.md").read_text()
                references = {}
                for line in contract.split("## Inputs", 1)[-1].splitlines():
                    match = INPUT_ROW.fullmatch(line.strip())
                    if match and match[1] == "reference":
                        if Path(match[2]).parts[0] not in {"references", "_config"} or not match[2].endswith(".md"):
                            raise RequestError("This stage names a reference outside references/.", 404)
                        references[match[2]] = within(self.root, match[2]).read_text()
                saved = {"identity": within(self.root, "IDENTITY.md").read_text(),
                         "routing": within(self.root, "CONTEXT.md").read_text(),
                         "contract": contract, "references": references}
            except (OSError, PipelineError) as exc:
                raise RequestError("This workspace has no ICM files for that stage.", 404) from exc
        model = stage in MODEL_STAGES
        delivery = {
            "reference": "System message, layer 3" if model else "Frozen with the instructions; no model reads it here",
            "working": "Data message, marked untrusted (layer 4)" if model else "Read by Python",
            "mechanical": "Python only; never sent to the model",
        }
        inputs, in_section = [], False
        for line in saved["contract"].splitlines():
            if line.startswith("## "):
                in_section = line.strip() == "## Inputs"
            match = in_section and INPUT_ROW.fullmatch(line.strip())
            if match:
                role, path, use = match.groups()
                try:
                    viewable = role != "reference" and bool(self.artifact_path(run, path))
                except (RequestError, PipelineError):
                    viewable = False
                inputs.append({"role": role, "path": path, "use": use,
                               "delivery": delivery[role], "saved": viewable})
        layers = [
            {"layer": 0, "name": "Identity", "source": "IDENTITY.md", "content": saved["identity"]},
            {"layer": 1, "name": "Routing", "source": "CONTEXT.md", "content": saved["routing"]},
            {"layer": 2, "name": "Stage contract", "source": f"stages/{stage}/CONTEXT.md",
             "content": saved["contract"]},
            *({"layer": 3, "name": "Reference", "source": name, "content": text}
              for name, text in saved["references"].items() if isinstance(text, str)),
        ]
        note = None
        if source is None and is_legacy(run):
            note = "This run uses an older runtime. The current contract is shown, and that runtime's may differ."
        return scrub({"run_id": run_id, "stage": stage, "generation": generation, "model": model,
                      "frozen": source is not None, "bundle": source, "rounds": rounds,
                      "layers": layers, "inputs": inputs, "note": note})

    def report_revision(self, run: Path) -> dict | None:
        """Expose an explicitly authored revision only while its evidence bindings match."""
        try:
            path = self.artifact_path(run, "factory/report-revision.json")
            if path.stat().st_size > 1_000_000:
                return None
            metadata = read_json(path)
            documents = read_record(self.artifact_path(run, "03_read/documents.json"), Documents)
            inputs = (*REVISION_INPUTS, *(f"03_read/texts/{doc.source.id}.md" for doc in documents.documents))
            if not isinstance(metadata, dict) or set(metadata.get("input_hashes", {})) != set(inputs):
                return None
            for relative in inputs:
                if digest(self.artifact_path(run, relative).read_bytes()) != metadata["input_hashes"][relative]:
                    return None
            revision = self.artifact_path(run, "report.reviewed.md").read_bytes()
            if len(revision) > 200000 or digest(revision) != metadata.get("revision_sha256"):
                return None
            content = revision.decode("utf-8")
            trace = self.report_traceability(run, content)
            if trace["issues"] or not trace["items"] or not all(trace["structure"].values()):
                return None
            return {"path": "report.reviewed.md", "content": content, "traceability": trace,
                    "note": "Editorial revision for structure and citations, based on approved evidence. The saved model audit applies to the original draft; this revision has not had a new model review."}
        except (PipelineError, RequestError, ValidationError, UnicodeError, TypeError):
            return None

    def report_traceability(self, run: Path, content: str) -> dict:
        headings = {match.group(1).strip().lower() for match in re.finditer(r"^#{1,6}\s+(.+)$", content, re.M)}
        structure = {"main_claim": bool(headings & {"main claim", "thesis"}),
                     "supporting_analysis": bool(headings & {"supporting analysis", "findings"}),
                     "conclusion": bool(headings & {"conclusion", "conclusions"}),
                     "references": bool(headings & {"references", "sources cited"})}
        try:
            evidence = read_record(self.artifact_path(run, "04_evidence/evidence.json"), EvidenceSet)
            documents = read_record(self.artifact_path(run, "03_read/documents.json"), Documents)
            catalog = read_record(self.artifact_path(run, "03_read/sources.json"), SourceInventory)
        except (PipelineError, RequestError, ValidationError) as exc:
            return {"structure": structure, "items": [], "sources": [], "follow_ups": [],
                    "issues": [safe_error(exc)]}
        problems = citation_issues(content, evidence, documents)
        by_id = {item.id: item for item in evidence.items}
        manifest = read_record(run / "manifest.json", RunManifest)
        read_review = next((review for review in reversed(manifest.reviews) if review.stage == "03_read"), None)
        sources = {source.id: source for source in catalog.sources}
        segments = {doc.source.id: {segment.id: segment.text for segment in doc.segments}
                    for doc in documents.documents}
        items, used = [], {}
        for evidence_id in dict.fromkeys(CITATION.findall(content)):
            item = by_id.get(evidence_id)
            if item is None:
                items.append({"id": evidence_id, "valid": False, "issues": [f"Unknown evidence {evidence_id}"]})
                continue
            source = sources.get(item.source_id)
            text = segments.get(item.source_id, {}).get(item.segment_id)
            issues = [issue for issue in problems if issue.startswith(f"{item.id}:")
                      or issue == f"Duplicate evidence ID: {item.id}"]
            if source is None:
                issues.append(f"{item.id}: source is missing from the library")
            source_path = f"03_read/texts/{item.source_id}.md"
            try:
                source_bytes = self.artifact_path(run, source_path).read_bytes()
                if not read_review or digest(source_bytes) != read_review.after_hashes.get(source_path):
                    issues.append(f"{item.id}: saved source text differs from its reviewed snapshot")
                marked = dict(re.findall(r"<!-- segment:(p\d+-b\d+) -->\s*\n(.*?)(?=\n\s*<!-- segment:|\Z)",
                                         source_bytes.decode("utf-8"), flags=re.S))
                if item.segment_id not in marked or marked[item.segment_id].strip() != text:
                    issues.append(f"{item.id}: selected segment differs from saved source text")
            except (RequestError, PipelineError, UnicodeError):
                source_path = None
                issues.append(f"{item.id}: saved source text is unavailable")
            pdf = source is not None and urlsplit(source.location).path.lower().endswith(".pdf")
            page = re.match(r"p(\d+)-", item.segment_id)
            location = (f"PDF page {page[1]} · " if pdf and page else "") + f"normalized segment {item.segment_id}"
            items.append(item.model_dump() | {
                "source": source.model_dump() if source else None, "source_path": source_path,
                "segment_text": text, "location": location, "valid": not issues, "issues": issues,
            })
            if source:
                used.setdefault(source.id, source.model_dump() | {"evidence_ids": []})["evidence_ids"].append(item.id)
        problems = list(dict.fromkeys([*problems, *(issue for item in items for issue in item["issues"])]))
        # Follow-up questions travel with the report, so each cited quote can show which it answers.
        return {"structure": structure, "items": items, "sources": list(used.values()),
                "follow_ups": [item.model_dump() for item in catalog.follow_ups], "issues": problems}

    def editable(self, run_id: str) -> set[str]:
        manifest = self.manifest(run_id)
        if manifest.status != "awaiting_review" or self.active_job(run_id):
            return set()
        stage = manifest.pending_stage
        if stage not in STAGES:
            return set()
        result = {f"{stage}/{name}" for name in CANONICAL[stage]}
        if is_legacy(self.locate(run_id)):
            result.discard("03_read/coverage.json")
        if stage == "03_read":
            result |= {str(p.relative_to(self.locate(run_id)))
                       for p in (self.locate(run_id) / "03_read/texts").glob("*.md")}
        return result

    def edit(self, run_id: str, payload: EditArtifact) -> dict:
        run = self.locate(run_id)
        if payload.path not in self.editable(run_id):
            raise RequestError("Only the current review handoff can be edited.", 409)
        with self.lock, run_lock(run):
            if payload.path not in self.editable(run_id):
                raise RequestError("The current handoff is busy or no longer editable.", 409)
            path = self.artifact_path(run, payload.path)
            if digest(path.read_bytes()) != payload.expected_sha256:
                raise RequestError("This file changed. Reload it before saving your edit.", 409)
            manifest = self.manifest(run_id)
            stage = manifest.pending_stage
            stage_root = run / stage
            backup = {str(p.relative_to(run)): p.read_text() for p in stage_root.rglob("*")
                      if p.is_file() and p.suffix in {".md", ".json"}}
            try:
                write_text(path, payload.content)
                runtime = Runtime(self.root, run)
                runtime.validate(stage)
                runtime.render_stage(stage)
            except Exception:
                for relative, content in backup.items():
                    write_text(within(run, relative), content)
                raise
        return self.artifact(run_id, payload.path)

    def files(self, run: Path) -> list[dict]:
        output = []
        for path in sorted(run.rglob("*")):
            if len(output) >= 1000:
                break
            if not path.is_file():
                continue
            relative = str(path.relative_to(run))
            try:
                allowed = self.artifact_path(run, relative)
                stat = allowed.stat()
            except (RequestError, PipelineError, OSError):
                continue  # A rerun can archive files while they are being listed.
            output.append({"path": relative, "size": stat.st_size, "modified": stat.st_mtime})
        return output

    def recorded_call(self, path: Path) -> dict | None:
        """What one saved call cost. Saved calls never change, so each is read once."""
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
        if key in self.recordings:
            return self.recordings[key]
        call = None
        with path.open("rb") as stream:
            kind = RECORDED_KIND.search(stream.read(64))
            if kind and kind[1] == b"model":
                stream.seek(0)
                record = json.loads(stream.read())
                usage = (record["response"].get("data") or {}).get("usage") or {}
                cost = usage.get("cost")
                call = {"kind": "model", "stage": record["request"].get("stage"),
                        "count": record.get("request_count", 0),
                        "retry": bool(record["request"].get("attempt")),
                        "prompt_tokens": usage.get("prompt_tokens") or 0,
                        "completion_tokens": usage.get("completion_tokens") or 0,
                        "cost": cost if isinstance(cost, (int, float)) else None}
            elif kind:
                stream.seek(max(0, stat.st_size - 400))
                counts = RECORDED_COUNT.findall(stream.read())
                if counts:
                    call = {"kind": kind[1].decode(), "stage": KIND_STAGE[kind[1].decode()],
                            "count": int(counts[-1])}
        self.recordings[key] = call
        return call

    def step_usage(self, run: Path, manifest: RunManifest) -> dict | None:
        """Model calls, tokens, cost, searches and downloads for each stage a live run has run."""
        if manifest.mode != "live":
            return None
        steps = {}
        for path in run.glob("factory/*/*.execution.json"):
            match = EXECUTION.fullmatch(path.stem)
            if match and path.parent.name.isdigit():
                steps[(int(path.parent.name), int(match[1]), match[2])] = read_json(path).get("before", {})
        approved = {(review.generation, review.round, review.stage) for review in manifest.reviews}
        totals: dict[tuple[int, int, str], dict] = {}
        cost, unpriced = 0.0, 0
        for path in run.glob("recordings/*.json"):
            call = self.recorded_call(path)
            if call is None:
                continue
            # A call belongs to the latest run of its stage that started before it.
            field = f"{call['kind']}_requests"
            mine = [key for key in steps if key[2] == call["stage"]]
            earlier = [key for key in mine if steps[key].get(field, 0) < call["count"]]
            key = (max(earlier, key=lambda key: steps[key].get(field, 0)) if earlier else
                   min(mine, key=lambda key: steps[key].get(field, 0)) if mine else
                   (manifest.generation, 0, call["stage"]))
            step = totals.setdefault(key, {
                "generation": key[0], "round": key[1], "stage": key[2], "approved": key in approved,
                "model_calls": 0, "retries": 0, "prompt_tokens": 0, "completion_tokens": 0,
                "cost": 0.0, "unpriced": 0, "searches": 0, "downloads": 0})
            if call["kind"] == "model":
                step["model_calls"] += 1
                step["retries"] += call["retry"]
                step["prompt_tokens"] += call["prompt_tokens"]
                step["completion_tokens"] += call["completion_tokens"]
                if call["cost"] is None:
                    step["unpriced"] += 1
                    unpriced += 1
                else:
                    step["cost"] += call["cost"]
                    cost += call["cost"]
            else:
                step["searches" if call["kind"] == "search" else "downloads"] += 1
        try:
            search_price = float(os.environ.get("SERPAPI_COST_PER_SEARCH", ""))
        except ValueError:
            search_price = None
        usage = manifest.usage
        return {"steps": sorted(totals.values(), key=lambda step: (step["generation"], step["round"],
                                                                    STAGES.index(step["stage"]))),
                "total": {"model_calls": usage.model_requests, "prompt_tokens": usage.prompt_tokens,
                          "completion_tokens": usage.completion_tokens, "searches": usage.search_requests,
                          "downloads": usage.fetch_requests, "cost": cost, "unpriced": unpriced,
                          "search_price": search_price if search_price and search_price > 0 else None}}

    def output_budget(self, run: Path, manifest: RunManifest) -> dict:
        """The output tokens each stage's model reply may use; never makes a model call.

        The current runtime gives Evidence and Draft more room for each research question beyond
        BASE_QUESTIONS. A saved runtime sends max_output_tokens at every stage.
        """
        limits = manifest.settings.limits
        scaled = not pinned_version(run)
        questions = None
        try:
            questions = len(read_json(run / "01_scope/plan.json")["subquestions"])
            # Read numbers follow-up questions for Evidence; Discover shows them a step earlier.
            for relative in ("03_read/sources.json", "02_discover/sources.json"):
                if (run / relative).exists():
                    questions += len(read_json(run / relative).get("follow_ups", []))
                    break
        except (PipelineError, OSError, KeyError, TypeError, AttributeError):
            questions = None  # No approved Scope yet, or a handoff is mid-edit.
        base, ceiling = limits.max_output_tokens, limits.output_token_ceiling
        stages = {stage: output_token_budget(limits, stage, questions)
                  if scaled and questions is not None else base for stage in STAGES}
        grown = stages[SCALED_STAGES[-1]]
        if not scaled:
            summary = f"{base:,} output tokens per model reply at every stage (saved runtime)."
        elif questions is None:
            summary = (f"{base:,} output tokens per model reply. Evidence and Draft get more for each "
                       f"research question beyond {BASE_QUESTIONS}, up to {ceiling:,}.")
        elif grown > base:
            summary = (f"{base:,} output tokens per model reply; Evidence and Draft get {grown:,} for "
                       f"{questions} research questions ({base:,} covers {BASE_QUESTIONS}, "
                       f"ceiling {ceiling:,}).")
        else:
            summary = (f"{base:,} output tokens per model reply. {questions} research "
                       f"question{'' if questions == 1 else 's'}; Evidence and Draft would get more "
                       f"beyond {BASE_QUESTIONS}, up to {ceiling:,}.")
        return {"scaled": scaled, "questions": questions, "base_questions": BASE_QUESTIONS,
                "base": base, "ceiling": ceiling if scaled else base, "stages": stages,
                "scaled_stages": list(SCALED_STAGES) if scaled else [], "summary": summary}

    def model_diagnostic(self, run: Path, manifest: RunManifest) -> dict | None:
        """Diagnose saved output; never make a model call or expose source text.

        Separates replies cut off at the output-token budget from complete replies that the
        stage's checks rejected, which a larger budget would not fix.
        """
        if manifest.status != "failed" or not manifest.pending_stage:
            return None
        budget = self.output_budget(run, manifest)["stages"][manifest.pending_stage]
        rows, latest_response = [], 0
        for path in (run / "recordings").glob("*.json"):
            if path.stat().st_size > 2_000_000:
                continue
            record = read_json(path)
            request = record.get("request", {})
            if record.get("kind") != "model" or request.get("stage") != manifest.pending_stage:
                continue
            if request.get("max_tokens") != budget:
                continue
            latest_response = max(latest_response, path.stat().st_mtime)
            response = record.get("response", {})
            data = response.get("data", {})
            if not response.get("ok") or not isinstance(data.get("content"), str):
                continue
            usage = data.get("usage") or {}
            tokens = usage.get("completion_tokens", 0) or 0
            messages = request.get("messages") or [{}]
            row = {"path": str(path.relative_to(run)), "attempt": request.get("attempt"),
                   "max_tokens": budget, "completion_tokens": tokens,
                   "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get(
                       "reasoning_tokens", 0),
                   "at_limit": bool(budget and tokens >= budget), "parse_error": None,
                   "modified": path.stat().st_mtime, "prompt": canonical(messages),
                   # A retry repeats the first prompt and adds why the first reply failed.
                   "retried": canonical(messages[:-1]) if request.get("attempt") else None,
                   "feedback": str(messages[-1].get("content", "")) if request.get("attempt") else ""}
            try:
                json.loads(data["content"])
            except json.JSONDecodeError as exc:
                row["parse_error"] = f"{exc.msg} (line {exc.lineno}, column {exc.colno})"
            rows.append(row)
        if not rows:
            return None
        rows.sort(key=lambda row: row["modified"], reverse=True)
        if latest_response > rows[0]["modified"]:
            return None  # A newer provider error supersedes these replies.
        prefix = "Model output remained invalid or unavailable after two attempts: "
        last = rows[0]
        if last["parse_error"]:
            attempts = [row for row in rows if row["parse_error"]][:2]
            kind = "output_token_limit" if all(row["at_limit"] for row in attempts) else "invalid_json"
        elif (manifest.error or "").startswith(prefix) and last["attempt"] == 1:
            first = next((row for row in rows if row["prompt"] == last["retried"]), None)
            attempts, kind = [row for row in (last, first) if row], "rejected"
            if any(row["parse_error"] or row["at_limit"] for row in attempts):
                return None
        else:
            return None  # The newest reply was valid JSON; the failure came from somewhere else.
        cap = attempts[0]["max_tokens"]
        if kind == "output_token_limit":
            message = (f"The saved model responses reached their {cap:,}-token output limit before "
                       "finishing valid JSON. Model-request count and response length are separate limits. "
                       f"{manifest.usage.model_requests} of "
                       f"{manifest.settings.limits.model_requests} model requests have been used. "
                       "Rerun this stage with a larger response allowance and concise evidence.")
        elif kind == "invalid_json":
            message = "Saved model responses contain invalid JSON. Inspect the attempt details before retrying."
        else:
            final = rejection(manifest.error.removeprefix(prefix))
            if len(attempts) == 2:
                attempts[1]["note"] = "Rejected: " + rejection(
                    last["feedback"].split("Validation errors: ", 1)[-1])
            attempts[0]["note"] = "Rejected: " + final
            used = " and ".join(f"{row['completion_tokens']:,}" for row in reversed(attempts))
            message = (f"{'Both replies were' if len(attempts) == 2 else 'The reply was'} complete "
                       f"({used} of {cap:,} output tokens), so the output-token budget was not the "
                       f"limit: the stage's checks rejected {'them' if len(attempts) == 2 else 'it'}. "
                       f"Last reason: {final} Retrying asks the model again under the same rules.")
        for row in attempts:
            for key in ("prompt", "retried", "feedback"):
                row.pop(key)
        return {"kind": kind, "message": message, "attempts": attempts}

    def can_reopen_evidence(self, run: Path, manifest: RunManifest) -> bool:
        """Only a failed saved review can reopen; failed generation needs a retry.

        The branch-channel check follows the locked LangGraph checkpoint format.
        Opening read-only avoids creating a checkpoint DB for untouched runs.
        """
        if (manifest.status != "failed" or manifest.pending_stage != "04_evidence"
                or manifest.mode == "replay"
                or "04_evidence/evidence.json" not in manifest.initial_hashes
                or not (run / "checkpoints.sqlite").is_file()):
            return False
        config = {"configurable": {"thread_id": f"{manifest.run_id}:{manifest.generation}"}}
        checkpoint = within(run, "checkpoints.sqlite")
        with sqlite3.connect(f"file:{checkpoint}?mode=ro", uri=True) as connection:
            saved = SqliteSaver(connection).get_tuple(config)
        if not saved:
            return False
        channels = saved.checkpoint["channel_values"]
        return (channels.get("pending_stage") == "04_evidence"
                and "branch:to:review_04_evidence" in channels)

    def reopen_evidence(self, run: Path, expected_review: str) -> None:
        with run_lock(run):
            manifest = read_record(run / "manifest.json", RunManifest)
            if expected_review != review_token(manifest):
                raise RequestError("The review gate changed before recovery. Reload and inspect it again.", 409)
            if not self.can_reopen_evidence(run, manifest):
                raise RequestError("Only a failed Evidence review with a saved checkpoint can reopen.", 409)
            runtime = Runtime(self.root, run)
            runtime.check_upstream("04_evidence")
            artifact = (run / "04_evidence/evidence.json").read_bytes()
            incident = run / f"factory/review-recovery/{manifest.generation}-{manifest.round}-{digest(artifact)[:12]}"
            incident.mkdir(parents=True, exist_ok=True)
            if not (incident / "incident.json").exists():
                (incident / "evidence.json").write_bytes(artifact)
                write_json(incident / "incident.json", {
                    "recorded_at": timestamp(), "error": manifest.error,
                    "evidence_sha256": digest(artifact), "usage": manifest.usage.model_dump(),
                    "note": "Reopened a failed saved Evidence review for explicit edits; no generation, approval, or external call.",
                })
            # Change only these values in the saved JSON. Writing the current RunManifest
            # would add fields that an older pinned runtime refuses to load.
            saved = read_json(run / "manifest.json")
            write_json(run / "manifest.json", saved | {"status": "awaiting_review", "error": None})

    def evidence_validation(self, run: Path) -> dict | None:
        if not (run / "04_evidence/evidence.json").is_file():
            return None
        try:
            evidence = read_record(self.artifact_path(run, "04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.artifact_path(run, "03_read/documents.json"), Documents)
        except (PipelineError, ValidationError, RequestError) as exc:
            return {"issues": [safe_error(exc)], "total": 0, "valid": 0, "items": []}
        issues = evidence_issues(evidence, docs)
        sources = {doc.source.id: {segment.id: segment.text for segment in doc.segments}
                   for doc in docs.documents}
        items = []
        for item in evidence.items:
            item_issues = [issue for issue in issues if issue.startswith(f"{item.id}:")
                           or issue == f"Duplicate evidence ID: {item.id}"]
            items.append({"id": item.id, "valid": not item_issues, "issues": item_issues,
                          "source_id": item.source_id, "segment_id": item.segment_id,
                          "segment_text": sources.get(item.source_id, {}).get(item.segment_id),
                          "source_path": f"03_read/texts/{item.source_id}.md"})
        return {"issues": issues, "total": len(items),
                "valid": sum(item["valid"] for item in items), "items": items}

    def reviewed_evidence(self, run: Path, manifest: RunManifest) -> dict | None:
        if manifest.pending_stage != "04_evidence" or manifest.mode == "replay":
            return None
        review = next((item for item in reversed(manifest.reviews) if item.stage == "04_evidence"), None)
        if not review:
            return None
        path = f"{review.snapshot}/04_evidence/evidence.json"
        try:
            saved = self.artifact_path(run, path).read_bytes()
            if digest(saved) != review.after_hashes.get("04_evidence/evidence.json"):
                raise PipelineError("The approved Evidence snapshot failed its integrity check.")
            approved = EvidenceSet.model_validate_json(saved)
            candidate_bytes = self.artifact_path(run, "04_evidence/evidence.json").read_bytes()
            candidate = EvidenceSet.model_validate_json(candidate_bytes)
            docs = read_record(self.artifact_path(run, "03_read/documents.json"), Documents)
            issues = evidence_issues(approved, docs)
            current_items = {canonical(item.model_dump(exclude={"id"})) for item in candidate.items}
            retained = sum(canonical(item.model_dump(exclude={"id"})) in current_items for item in approved.items)
            return {"path": path, "round": review.round, "generation": review.generation,
                    "count": len(approved.items), "retained": retained, "issues": issues,
                    "current_sha256": digest(candidate_bytes), "approved_sha256": digest(saved),
                    "can_restore": manifest.status == "awaiting_review" and not issues}
        except (PipelineError, ValidationError, RequestError) as exc:
            return {"path": path, "count": 0, "retained": 0, "issues": [safe_error(exc)],
                    "can_restore": False}

    def restore_evidence(self, run: Path, expected_review: str, expected_evidence: str) -> None:
        """Restore reviewed records explicitly; preserve new candidates and source text."""
        with run_lock(run):
            manifest = read_record(run / "manifest.json", RunManifest)
            if expected_review != review_token(manifest):
                raise PipelineError("The review gate changed before restoration. Reload and inspect it.")
            prior = self.reviewed_evidence(run, manifest)
            if not prior or not prior["can_restore"]:
                raise PipelineError("Approved Evidence cannot be restored against the current source segments.")
            if expected_evidence != prior["current_sha256"]:
                raise PipelineError("Candidate Evidence changed. Inspect it before restoring approved records.")
            runtime = Runtime(self.root, run)
            runtime.check_upstream("04_evidence")
            path = self.artifact_path(run, "04_evidence/evidence.json")
            before = path.read_bytes()
            candidate = EvidenceSet.model_validate_json(before)
            approved = read_record(self.artifact_path(run, prior["path"]), EvidenceSet)
            restored = EvidenceSet(
                items=approved.items, followup_queries=candidate.followup_queries,
                gaps=list(dict.fromkeys([*approved.gaps, *candidate.gaps,
                     "Any additional findings from this pass require review before inclusion in the restored evidence set."])),
            )
            archive = run / f"factory/evidence-restores/{manifest.generation}-{manifest.round}-{secrets.token_hex(6)}"
            archive.mkdir(parents=True)
            (archive / "candidate-before.json").write_bytes(before)
            view = run / "04_evidence/evidence.md"
            old_view = view.read_bytes() if view.exists() else None
            try:
                # Only the fields the saved records have: an older runtime rejects newer ones, such
                # as an evidence title before schema 9.
                write_json(path, restored.model_dump(mode="json", exclude_unset=True))
                runtime.validate("04_evidence")
                runtime.render_stage("04_evidence")
            except Exception:
                path.write_bytes(before)
                if old_view is not None:
                    view.write_bytes(old_view)
                raise
            write_json(archive / "restoration.json", {
                "recorded_at": timestamp(), "approved_snapshot": prior["path"],
                "approved_sha256": prior["approved_sha256"],
                "candidate_before_sha256": digest(before), "restored_sha256": digest(path.read_bytes()),
                "restored_items": len(restored.items), "usage": manifest.usage.model_dump(),
                "note": "Explicit restoration for review; new candidate output archived, new sources retained, no external calls or approval.",
            })

    def can_follow_up(self, run: Path, manifest: RunManifest) -> bool:
        """Mirror the graph's rule for returning to Discover after Evidence."""
        if manifest.status != "awaiting_review" or manifest.pending_stage != "04_evidence":
            return False
        guarded = (run / "03_read/coverage.json").exists()  # The first runtime has no coverage record.
        try:
            evidence = read_json(run / "04_evidence/evidence.json")
            inventory = read_json(run / f"{'03_read' if guarded else '02_discover'}/sources.json")
        except PipelineError:
            return False
        limits, usage = manifest.settings.limits, manifest.usage
        rounds = manifest.semantic_round if guarded else manifest.round
        return bool(evidence.get("followup_queries") and rounds < limits.followup_rounds
                    and len(inventory.get("sources", [])) < limits.sources
                    and usage.search_requests < limits.search_requests
                    and (not guarded or usage.fetch_requests < limits.fetch_requests))

    def skip_follow_up(self, run: Path, expected_review: str) -> None:
        """Approving Evidence goes on to Draft; unrun searches stay visible as open questions."""
        with run_lock(run):
            manifest = read_record(run / "manifest.json", RunManifest)
            if expected_review != review_token(manifest):
                raise PipelineError("The review gate changed before approval. Reload and inspect it.")
            path = self.artifact_path(run, "04_evidence/evidence.json")
            before = path.read_bytes()
            evidence = read_json(path)
            queries = evidence.get("followup_queries")
            if not queries:
                return
            # Edit the saved JSON rather than a current model, so older runtimes can still read it.
            evidence["gaps"] = [*evidence["gaps"], *(f"Unperformed follow-up suggestion: {q}" for q in queries)]
            evidence["followup_queries"] = []
            try:
                write_json(path, evidence)
                Runtime(self.root, run).validate("04_evidence")
            except Exception:
                path.write_bytes(before)
                raise
            # Lets the history tell this apart from a reviewer's own edit.
            write_json(run / f"factory/follow-up-skips/{manifest.generation}-{manifest.round}.json", {
                "recorded_at": timestamp(), "queries": queries,
                "before_sha256": digest(before), "after_sha256": digest(path.read_bytes()),
            })

    def follow_up_skips(self, run: Path) -> dict[str, str]:
        records = [read_json(path) for path in sorted((run / "factory/follow-up-skips").glob("*.json"))]
        return {record["after_sha256"]: record["before_sha256"] for record in records}

    # History cleanup. Removing moves the whole run folder into runs/.trash, where the run list,
    # the CLI and every run lookup stop seeing it, so it can come back intact until it is purged.
    def removed(self) -> list[dict]:
        items = []
        for path in (self.root / "runs" / TRASH).glob("*/manifest.json"):
            try:
                manifest = read_record(path, RunManifest)
                note = path.parent.parent / f"{path.parent.name}.json"
                items.append({"run_id": path.parent.name,
                              "question": read_json(path.parent / "brief.json").get("question", "Untitled"),
                              "mode": manifest.mode, "status": manifest.status,
                              "started_at": manifest.started_at,
                              "removed_at": read_json(note).get("removed_at") if note.is_file() else None})
            except (PipelineError, OSError, ValueError):
                continue
        return sorted(items, key=lambda item: item["removed_at"] or "", reverse=True)

    def replay_readers(self) -> dict[str, set[str]]:
        """Unfinished replays read reviewed edits from their source run as they go."""
        readers: dict[str, set[str]] = {}
        for path in (self.root / "runs").glob("*/manifest.json"):
            try:
                manifest = read_record(path, RunManifest)
            except (PipelineError, OSError):
                continue
            if manifest.replay_source and manifest.status != "complete":
                readers.setdefault(Path(manifest.replay_source).name, set()).add(path.parent.name)
        return readers

    def remove_runs(self, payload: HistoryChange) -> dict:
        trash, removed, skipped = self.root / "runs" / TRASH, [], []
        with self.lock:  # Held so no task can be queued for a run while it moves.
            readers = self.replay_readers()
            replays = set().union(*readers.values())
            wanted = list(dict.fromkeys(payload.run_ids))
            for run_id in sorted(wanted, key=lambda item: item not in replays):
                try:
                    run = self.locate(run_id)
                    if self.active_job(run_id):
                        raise RequestError("It has a task running or queued.")
                    if readers.get(run_id, set()) - set(wanted):
                        raise RequestError("An unfinished replay still reads it. Remove the replay too.")
                    target = within(trash, run_id)
                    if target.exists():
                        raise RequestError("A removed run with this ID already exists.")
                    trash.mkdir(exist_ok=True)
                    with run_lock(run):  # Refuses while a terminal command uses the run.
                        run.rename(target)
                    write_json(trash / f"{run_id}.json", {"removed_at": timestamp()})
                    removed.append(run_id)
                except (RequestError, PipelineError, OSError) as exc:
                    skipped.append({"run_id": run_id, "reason": str(exc) if isinstance(exc, RequestError)
                                    else safe_error(exc)})
        return {"removed": removed, "skipped": skipped}

    def restore_runs(self, payload: HistoryChange) -> dict:
        trash, restored, skipped = self.root / "runs" / TRASH, [], []
        with self.lock:
            for run_id in dict.fromkeys(payload.run_ids):
                try:
                    source = self.removed_run(run_id)
                    target = within(self.root / "runs", run_id)
                    if target.exists():
                        raise RequestError("A run with this ID is already in your history.")
                    source.rename(target)
                    (trash / f"{run_id}.json").unlink(missing_ok=True)
                    restored.append(run_id)
                except (RequestError, PipelineError, OSError) as exc:
                    skipped.append({"run_id": run_id, "reason": str(exc) if isinstance(exc, RequestError)
                                    else safe_error(exc)})
        return {"restored": restored, "skipped": skipped}

    def purge_runs(self, payload: HistoryChange) -> dict:
        """Permanently delete removed runs. Only runs already in the trash can be purged."""
        trash, deleted, skipped = self.root / "runs" / TRASH, [], []
        with self.lock:
            for run_id in dict.fromkeys(payload.run_ids):
                try:
                    shutil.rmtree(self.removed_run(run_id))
                    (trash / f"{run_id}.json").unlink(missing_ok=True)
                    deleted.append(run_id)
                except (RequestError, PipelineError, OSError) as exc:
                    skipped.append({"run_id": run_id, "reason": str(exc) if isinstance(exc, RequestError)
                                    else safe_error(exc)})
        return {"deleted": deleted, "skipped": skipped}

    def removed_run(self, run_id: str) -> Path:
        trash = self.root / "runs" / TRASH
        if not RUN_ID.fullmatch(run_id) or (trash / run_id).is_symlink():
            raise RequestError("Invalid run ID.")
        path = within(trash, run_id)
        if not (path / "manifest.json").is_file():
            raise RequestError("It is not among the removed runs.")
        return path

    def source_text(self, run: Path, authored: bool) -> dict[str, dict]:
        """Describe saved text so a reviewer can spot cookie banners and catalogue stubs.

        New runs record each source's quality, and coverage skips thin ones. Older runs count any
        source with text as usable, so for them a length check only warns.
        """
        path = run / "03_read/documents.json"
        if not path.is_file():
            return {}
        try:
            documents = read_json(path).get("documents", [])
        except PipelineError:
            return {}
        output = {}
        for document in documents:
            source, text = document["source"], " ".join(segment["text"] for segment in document["segments"])
            measured = "quality" in source
            # Demo fixtures are deliberately brief, so length says nothing about them.
            short = source["quality"] == "thin" if measured else (
                bool(text) and not authored and len(text) < SHORT_SOURCE_CHARS)
            # Schema 8: the saved text shares too few words with the source's title and preview.
            off_topic = source.get("quality") == "off_topic"
            output[source["id"]] = {
                "characters": len(text), "short": short, "off_topic": off_topic,
                "topic_words": source.get("topic_words", 0),
                "topic_words_found": source.get("topic_words_found", 0),
                "opening": text[:240] if short or off_topic else "",
                "usable": bool(text) and not (measured and (short or off_topic)),
                "selected": [segment["id"] for segment in document["segments"]],
                "pinned": source.get("pinned_segments", []),
            }
        return output

    def draft(self, run: Path) -> dict | None:
        try:
            content = self.artifact_path(run, "05_draft/draft.md").read_text(errors="replace")
        except (RequestError, PipelineError, OSError):
            return None
        if len(content) > 200000:
            return None
        return {"content": content, "traceability": self.report_traceability(run, content)}

    def detail(self, run_id: str) -> dict:
        run = self.locate(run_id)
        # Read jobs before the manifest. In the other order, a task that finishes in
        # between leaves a "running" manifest with no task, which looks like a crash.
        with self.lock:
            relevant_jobs = [self.public_job(job) for job in self.jobs.values()
                             if run_id in {job["run_id"], job["target_run_id"]}]
        manifest = self.manifest(run_id)
        guarded = not is_legacy(run)
        files = self.files(run)
        paths = {file["path"] for file in files}
        stages, skips = [], self.follow_up_skips(run)
        for stage, (label, caption, description, kind) in zip(STAGES, META, strict=True):
            canonical_paths = [f"{stage}/{name}" for name in CANONICAL[stage]
                               if guarded or name != "coverage.json"]
            review = next((r for r in reversed(manifest.reviews) if r.stage == stage), None)
            has_output = all(path in paths for path in canonical_paths)
            status = "queued"
            if has_output and review:
                status = "complete"
            if manifest.pending_stage == stage:
                status = {"awaiting_review": "review", "failed": "failed", "running": "running"}.get(
                    manifest.status, status
                )
            elif has_output and not review:
                status = "ready"
            if manifest.status == "complete" and has_output:
                status = "complete"
            stage_files = [file for file in files if file["path"].startswith(stage + "/")]
            # Queued and running stages have no current handoff to edit: their last review
            # belongs to an earlier round, and initial_hashes to the previous stage.
            edited = False
            if status in {"review", "failed"}:
                edited = any(relative.startswith(stage + "/") and relative != COVERAGE
                             and (run / relative).exists()
                             and digest((run / relative).read_bytes()) != hash_
                             for relative, hash_ in manifest.initial_hashes.items())
            elif status == "complete" and review:
                edited = any(review.before_hashes.get(relative) != review.after_hashes.get(relative)
                             and review.before_hashes.get(relative) != skips.get(review.after_hashes.get(relative), "")
                             for relative in {*review.before_hashes, *review.after_hashes} - {COVERAGE})
            stages.append({"id": stage, "label": label, "caption": caption, "description": description,
                           "kind": kind, "status": status, "edited": edited,
                           "files": stage_files, "handoffs": canonical_paths})
        brief = read_json(run / "brief.json")
        summary = {}
        for name, relative in {"plan": "01_scope/plan.json", "sources": "03_read/sources.json",
                               "inventory": "02_discover/sources.json", "evidence": "04_evidence/evidence.json",
                               "audit": "06_verify/audit.json", "coverage": "03_read/coverage.json"}.items():
            if relative in paths:
                try:
                    summary[name] = read_json(run / relative)
                except PipelineError:
                    summary[name] = {"preview_error": "This handoff needs valid JSON."}
        planned = summary.get("plan", {}).get("queries", [])
        inventory = summary.get("inventory", {})
        executed = inventory.get("queries", [])
        search_info = {
            "used": manifest.usage.search_requests, "limit": manifest.settings.limits.search_requests,
            "planned_queries": planned, "executed_queries": executed,
            "omitted_queries": [query for query in planned if query not in executed],
            "saved_limit_warning": any("Search request limit" in note for note in inventory.get("notes", [])),
        }
        catalog = summary.get("sources", summary.get("inventory", {}))
        sources = catalog.get("sources", [])
        source_text = self.source_text(run, bool(manifest.fixture))
        target = manifest.settings.limits.target_sources
        if not guarded:
            target = min(3, manifest.settings.limits.sources)
            if manifest.fixture in {"architecture", "urban-trees"}:
                target = min(target, len(read_json(self.root / f"fixtures/{manifest.fixture}.json")["sources"]))
        counts = {"selected": len(sources), "usable": sum(text["usable"] for text in source_text.values()), "target": target,
                  "unavailable": sum(s.get("status") in {"failed", "unavailable", "temporary_error", "unsupported"} for s in sources),
                  "access_denied": sum(s.get("http_status") == 403 or "HTTP 403" in s.get("note", "") for s in sources),
                  "readable": sum(bool(text["selected"]) for text in source_text.values()), "short": sum(text["short"] for text in source_text.values()),
                  "off_topic": sum(text["off_topic"] for text in source_text.values()),
                  "reserves": len(catalog.get("candidates", []))}
        limits = manifest.settings.limits
        can_recover = (guarded and manifest.status == "awaiting_review" and manifest.pending_stage == "03_read"
                       and manifest.acquisition_round < limits.acquisition_rounds
                       and manifest.usage.fetch_requests < limits.fetch_requests
                       and len(sources) < limits.sources
                       and (counts["reserves"] > 0 or manifest.usage.search_requests < limits.search_requests))
        result = {"run_id": run_id, "question": summary.get("plan", {}).get("question", brief["question"]),
                  "brief": brief, "manifest": manifest.model_dump(), "stages": stages, "files": files,
                  "summary": summary, "jobs": relevant_jobs, "guided": self.preferences(run).get("guided", True),
                  "editable": sorted(self.editable(run_id)), "report_available": "report.md" in paths,
                  "review_token": review_token(manifest),
                  "diagnostic": self.model_diagnostic(run, manifest), "search_budget": search_info,
                  "output_budget": self.output_budget(run, manifest),
                  "evidence_validation": self.evidence_validation(run),
                  "can_reopen_evidence": self.can_reopen_evidence(run, manifest),
                  "reviewed_evidence": self.reviewed_evidence(run, manifest),
                  "source_text": source_text, "draft": self.draft(run) if "05_draft/draft.md" in paths else None,
                  "guardrails": guarded, "source_counts": counts, "can_find_more": bool(can_recover),
                  "can_follow_up": self.can_follow_up(run, manifest), "follow_up_skips": skips,
                  "step_usage": self.step_usage(run, manifest)}
        result["revision"] = digest(canonical(result))
        return scrub(result)

    def state(self) -> dict:
        runs = []
        for path in (self.root / "runs").glob("*/manifest.json"):
            try:
                manifest = read_record(path, RunManifest)
                brief = read_json(path.parent / "brief.json")
                job = self.active_job(path.parent.name)
                runs.append({"run_id": path.parent.name, "question": brief.get("question", "Untitled"),
                             "mode": manifest.mode, "status": manifest.status,
                             "stage": manifest.pending_stage, "started_at": manifest.started_at,
                             "modified": path.stat().st_mtime, "busy": bool(job),
                             "job_status": job["status"] if job else None})
            except (PipelineError, OSError):
                continue
        runs.sort(key=lambda item: item["modified"], reverse=True)
        result = {"runs": runs, "removed": self.removed(), "credentials": self.credentials(),
                  "profile": {"model": os.environ.get("HF_MODEL_ID", "Qwen/Qwen3-32B:deepinfra"),
                              "provider": os.environ.get("HF_PROVIDER", "auto")}}
        if self.native is not None:
            result["native"] = self.native.capabilities()
        result["revision"] = digest(canonical(result))
        return scrub(result)

    @staticmethod
    def credentials() -> dict[str, bool]:
        return {name: bool(os.environ.get(variable)) for name, variable in CREDENTIALS.items()}

    def native_request(self, kind: str, data) -> dict:
        """Hand a request to the iPhone app. The desktop dashboard has no such routes."""
        if self.native is None:
            raise RequestError("Not found.", 404)
        if kind == "keys":
            payload = NativeKeys.model_validate(data)
            with self.lock:
                if any(job["status"] in {"queued", "running"} for job in self.jobs.values()):
                    raise RequestError("Wait for the current stage to finish before changing keys.",
                                       409)
                # The bridge writes the Keychain and os.environ; "" becomes a removal.
                self.native.save_keys({variable: getattr(payload, name) or None
                                       for name, variable in CREDENTIALS.items()
                                       if getattr(payload, name) is not None})
            return {"credentials": self.credentials()}
        if kind == "pdf":
            payload = NativeShare.model_validate(data)
            share, arguments, failure = self.native.share_pdf, (payload.title,), "PDF"
        else:
            payload = NativeFile.model_validate(data)
            share, arguments, failure = self.native.share_file, (payload.name, payload.content), "file"
        try:
            share(*arguments)
        except Exception as exc:
            raise RequestError(f"This device could not share the {failure}.", 500) from exc
        return {"shared": True}


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, dashboard: Dashboard, allowed_hosts=()):
        self.dashboard = dashboard
        # Extra Host names reached through a local HTTPS proxy such as `tailscale serve`.
        # The socket stays on loopback either way.
        self.allowed_hosts = frozenset(allowed_hosts)
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "ResearchDashboard/1.0"

    def log_message(self, format, *args):
        # Requests may contain private artifact names; avoid request/body/header logs.
        pass

    def send_bytes(self, status: int, body: bytes, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status: int, value):
        self.send_bytes(status, json.dumps(scrub(value), ensure_ascii=False).encode())

    def guard(self, *, api=False, mutation=False):
        port = self.server.server_address[1]
        host = self.headers.get("Host", "")
        # Each accepted Origin, mapped to the one Host it is same-origin with. Loopback is plain
        # HTTP; a host allowed with --allow-host is only reached over HTTPS.
        origins = {f"http://127.0.0.1:{port}": f"127.0.0.1:{port}",
                   f"http://localhost:{port}": f"localhost:{port}"}
        origins.update({f"https://{name}": name for name in self.server.allowed_hosts})
        if host not in origins.values():
            raise RequestError("This dashboard only accepts its local address or a host allowed "
                               "with --allow-host.", 403)
        origin = self.headers.get("Origin")
        if origin and origin not in origins:
            raise RequestError("Cross-origin access is not allowed.", 403)
        if mutation and origins.get(origin) != host:
            raise RequestError("A same-origin browser request is required.", 403)
        if api and not hmac.compare_digest(self.headers.get("X-Dashboard-Token", ""), self.server.dashboard.token):
            raise RequestError("Reload the dashboard to refresh its local session.", 403)

    def do_GET(self):
        try:
            self.guard()
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            if path in STATIC_FILES:
                filename, content_type = STATIC_FILES[path]
                body = (STATIC / filename).read_bytes()
                if path == "/":
                    body = body.replace(b"__DASHBOARD_TOKEN__", self.server.dashboard.token.encode())
                return self.send_bytes(200, body, content_type)
            self.guard(api=True)
            app = self.server.dashboard
            if path == "/api/state":
                return self.json(200, app.state())
            if match := re.fullmatch(r"/api/jobs/([a-f0-9]+)", path):
                return self.json(200, app.get_job(match[1]))
            if match := re.fullmatch(r"/api/runs/([^/]+)", path):
                return self.json(200, app.detail(match[1]))
            if match := re.fullmatch(r"/api/runs/([^/]+)/artifact", path):
                relative = parse_qs(parsed.query).get("path", [""])[0]
                return self.json(200, app.artifact(match[1], relative))
            if match := re.fullmatch(r"/api/runs/([^/]+)/icm", path):
                stage = parse_qs(parsed.query).get("stage", [""])[0]
                return self.json(200, app.icm(match[1], stage))
            raise RequestError("Not found.", 404)
        except Exception as exc:
            self.error(exc)

    def do_POST(self):
        try:
            self.guard(api=True, mutation=True)
            path = unquote(urlsplit(self.path).path)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise RequestError("Send a JSON request.", 415)
            length = int(self.headers.get("Content-Length", "0"))
            body_limit = 14_100_000 if re.fullmatch(r"/api/runs/[^/]+/documents", path) else (
                1_000_000 if path == "/api/native/file" and self.server.dashboard.native else 256000)
            if length <= 0 or length > body_limit:
                raise RequestError("Request body is missing or too large.", 413)
            try:
                data = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError) as exc:
                raise RequestError("Invalid JSON.") from exc
            path = unquote(urlsplit(self.path).path)
            app = self.server.dashboard
            if path == "/api/runs":
                return self.json(202, app.start(NewRun.model_validate(data)))
            if match := re.fullmatch(r"/api/runs/([^/]+)/actions", path):
                return self.json(202, app.act(match[1], Action.model_validate(data)))
            if match := re.fullmatch(r"/api/runs/([^/]+)/artifact", path):
                return self.json(200, app.edit(match[1], EditArtifact.model_validate(data)))
            if match := re.fullmatch(r"/api/runs/([^/]+)/documents", path):
                return self.json(202, app.add_document(match[1], DocumentUpload.model_validate(data)))
            if match := re.fullmatch(r"/api/history/(remove|restore|purge)", path):
                change = {"remove": app.remove_runs, "restore": app.restore_runs, "purge": app.purge_runs}
                return self.json(200, change[match[1]](HistoryChange.model_validate(data)))
            if match := re.fullmatch(r"/api/native/(keys|pdf|file)", path):
                return self.json(200, app.native_request(match[1], data))
            raise RequestError("Not found.", 404)
        except Exception as exc:
            self.error(exc)

    def error(self, exc: Exception):
        if isinstance(exc, RequestError):
            return self.json(exc.status, {"error": str(exc)})
        if isinstance(exc, ValidationError):
            detail = "; ".join(error["msg"] for error in exc.errors(include_input=False, include_url=False))
            return self.json(422, {"error": detail})
        if isinstance(exc, PipelineError):
            return self.json(422, {"error": safe_error(exc)})
        if isinstance(exc, (OSError, ValueError)):
            return self.json(400, {"error": "The requested file or data could not be read."})
        self.json(500, {"error": "The local dashboard could not complete this request."})


def allowed_host(value: str) -> str:
    """Parse one --allow-host value: an exact hostname, with a port only if not 443."""
    name = value.strip().lower()
    match = ALLOWED_HOST.fullmatch(name)
    if not match or len(match["name"]) > 253 or (match["port"] and int(match["port"]) > 65535):
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a hostname. Give one exact name, such as mac.example.ts.net, "
            "with no scheme, path, or wildcard.")
    if match["port"] == "443":
        raise argparse.ArgumentTypeError("Leave out :443; browsers do not send the default HTTPS port.")
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--workspace", type=Path, default=ROOT)
    parser.add_argument(
        "--allow-host", action="append", default=[], type=allowed_host, metavar="NAME",
        help="Also accept requests for https://NAME, such as the name `tailscale serve` gives this "
             "Mac. The server still listens only on 127.0.0.1. Repeat for more names.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Use a port from 1 to 65535.")
    root = args.workspace.resolve()
    if not (root / "IDENTITY.md").exists():
        parser.error("The workspace needs IDENTITY.md and the pipeline stage contracts.")
    app = Dashboard(root)
    try:
        server = DashboardServer(("127.0.0.1", args.port), app, args.allow_host)
    except OSError as exc:
        app.close()
        parser.error(f"Could not start the local server on port {args.port}: {exc}")
    print(f"Research Relay: http://127.0.0.1:{args.port}", flush=True)
    for name in sorted(set(args.allow_host)):
        print(f"Also accepting https://{name} through a local HTTPS proxy. "
              "Anyone who can reach that address can start paid research.", flush=True)
    print("Keys stay on the local server. Live research sends requests to the configured services.", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("Stopping after any active stage returns; no further stages will be approved.", flush=True)
    finally:
        server.server_close()
        app.close()


if __name__ == "__main__":
    main()
