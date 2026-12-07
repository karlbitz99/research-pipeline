"""The LangGraph runtime. Files carry research data; checkpoints carry control state."""

import base64
import importlib.metadata
import platform
import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict
from urllib.parse import quote

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import ValidationError

from .acquisition import (
    FetchBudgetExceeded,
    assess_coverage,
    classify_failure,
    prose_chars,
    rank_candidates,
    rank_followup,
    same_work,
    select_initial,
)
from .adapters import FixtureClient, LiveClient, Recorder, source_id
from .context import bundle, messages
from .models import (
    MAX_SELECTIONS,
    SCALED_STAGES,
    SELECTIONS,
    STAGES,
    Audit,
    CoverageAssessment,
    Document,
    Documents,
    EvidenceSelections,
    EvidenceSet,
    FollowUp,
    FollowUps,
    ReportComposition,
    ResearchBrief,
    ResearchPlan,
    ReviewDecision,
    RunManifest,
    Segment,
    SemanticReview,
    Settings,
    Source,
    SourceInventory,
    output_token_budget,
)
from .reporting import (
    answer_issues,
    binding_picks,
    compose,
    composition_issues,
    empty_report,
    evidence_title_issues,
    follow_up_mark,
    group_passages,
    non_answer_issues,
    passages_for,
    pick_issues,
    prompt_chars,
    provenance,
    report_issues,
    resolve_selections,
    selection_issues,
)
from .sources import (
    canonical_url,
    content_type_for,
    extract,
    off_topic,
    select_text,
    topic_match,
)
from .storage import (
    PipelineError,
    canonical,
    digest,
    now,
    read_json,
    read_record,
    safe_error,
    within,
    write_json,
    write_text,
)
from .validation import CITATION, evidence_issues

# Read sizes source text to fit the Evidence prompt, before that prompt exists. These leave room
# for the instructions and coverage record, and for each source's heading and coverage note.
EVIDENCE_OVERHEAD, SOURCE_OVERHEAD = 8000, 400
# A Draft rejected for any reason is reminded of the rule a retry most often breaks while fixing
# another: a reply told to cite a pick wrote "[E8]" into its prose.
DRAFT_RETRY_HINT = ("Keep every text field plain prose. Put evidence IDs only in evidence_ids, "
                    "never as [E1] or any other citation in the text.")


class GraphState(TypedDict, total=False):
    entry_stage: str
    pending_stage: str
    round: int
    followup_queries: list[str]
    next_stage: str
    semantic_round: int
    acquisition_round: int
    desired_usable_sources: int
    reading_goal: int
    # Why the relay returned to Discover: "follow_up" questions from Evidence, or "coverage".
    query_purpose: str


def stage_name(value: str) -> str:
    matches = [stage for stage in STAGES if value in {stage, stage[:2], stage[3:]}]
    if not matches:
        raise PipelineError(f"Unknown stage {value}; use 01 through 06.")
    return matches[0]


def dependency_versions() -> dict[str, str]:
    return {"python": platform.python_version()} | {name: importlib.metadata.version(name) for name in (
        "icm-research-pipeline", "langgraph", "langgraph-checkpoint-sqlite", "huggingface-hub",
        "pydantic", "pypdf", "trafilatura", "typer", "httpx",
    )}


def implementation_hash() -> str:
    return digest(canonical({path.name: digest(path.read_bytes())
                             for path in sorted(Path(__file__).parent.glob("*.py"))}))


def checked_settings(data: dict) -> Settings:
    """Validate limits with a message the CLI and dashboard can show."""
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        problems = []
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"] if part != "limits")
            message = error["msg"].removeprefix("Value error, ")
            problems.append(f"{field}: {message}" if field else message)
        raise PipelineError("Invalid limits: " + "; ".join(problems)) from exc


def make_run(workspace: Path, brief: ResearchBrief, mode: str, settings: Settings,
             inputs: list[Path] | None = None, fixture: str | None = None) -> Path:
    if mode not in {"demo", "live"}:
        raise PipelineError("New research must select demo or live mode.")
    settings = settings.model_copy(deep=True)
    settings.limits.target_sources = min(settings.limits.target_sources, settings.limits.sources)
    settings = checked_settings(settings.model_dump())
    if settings.limits.candidate_pool < settings.limits.target_sources:
        raise PipelineError("The candidate pool cannot be smaller than the usable-source target.")
    if mode == "demo" and fixture:
        count = len(read_json(workspace / "fixtures" / f"{fixture}.json")["sources"])
        settings.limits.target_sources = min(settings.limits.target_sources, count)
    # Credential validation happens before creating a live run or sending any request.
    if mode == "live":
        placeholder = RunManifest(
            run_id="preflight", started_at=now(), mode="live", settings=settings, dependencies={}
        )
        LiveClient(placeholder)
    run_id = now()[:10] + "-" + uuid.uuid4().hex[:10]
    run = workspace / "runs" / run_id
    run.mkdir(parents=True)
    try:
        copied = []
        for path in inputs or []:
            path = path.expanduser().resolve()
            if path.suffix.lower() not in {".pdf", ".md"} or not path.is_file():
                raise PipelineError("Local inputs must be existing .pdf or .md files.")
            if path.stat().st_size > settings.limits.download_bytes:
                raise PipelineError("A local input exceeds the configured size limit.")
            body = path.read_bytes()
            relative = f"inputs/{digest(body)[:12]}-{path.name}"
            target = within(run, relative)
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(body)
            copied.append(relative)
        brief = brief.model_copy(update={"inputs": list(dict.fromkeys(copied))})
        manifest = RunManifest(
            schema_version=9, report_format="structured-v1", run_id=run_id, started_at=now(), mode=mode, fixture=fixture,
            brief_sha256=digest(canonical(brief.model_dump())),
            implementation_sha256=implementation_hash(),
            settings=settings, dependencies=dependency_versions(),
        )
        write_json(run / "brief.json", brief)
        write_json(run / "manifest.json", manifest)
        for name in ("uv.lock", "pyproject.toml"):
            if (workspace / name).exists():
                (run / "environment").mkdir(exist_ok=True)
                shutil.copy2(workspace / name, run / "environment" / name)
        return run
    except Exception:
        shutil.rmtree(run)
        raise


def derive_run(workspace: Path, source_run: Path, settings: Settings,
               extra_document: tuple[str, bytes] | None = None) -> Path:
    """Create an explicit guarded copy; never mutate or execute the source run."""
    original = read_record(source_run / "manifest.json", RunManifest)
    if original.mode == "replay":
        raise PipelineError("Replay runs are frozen. Create the copy from the original run.")
    scope_review = next((review for review in reversed(original.reviews) if review.stage == "01_scope"), None)
    if not scope_review:
        raise PipelineError("Approve Scope before creating a source-recovery copy.")
    for relative, expected in scope_review.after_hashes.items():
        if digest(within(source_run, relative).read_bytes()) != expected:
            raise PipelineError("The approved Scope changed; review it before creating a copy.")
    brief = read_record(source_run / "brief.json", ResearchBrief)
    read_record(source_run / "01_scope/plan.json", ResearchPlan)
    if extra_document:
        name, body = extra_document
        if Path(name).name != name or Path(name).suffix.lower() not in {".pdf", ".md"}:
            raise PipelineError("Choose a PDF or Markdown filename without directory components.")
        if not body or len(body) > settings.limits.download_bytes:
            raise PipelineError("The document is empty or exceeds the download-size limit.")
    target = make_run(workspace, brief, original.mode, settings, fixture=original.fixture)
    try:
        for relative in brief.inputs:
            source = within(source_run, relative)
            if not relative.startswith("inputs/"):
                raise PipelineError("Only explicit snapshotted inputs can be inherited.")
            destination = within(target, relative)
            destination.parent.mkdir(exist_ok=True)
            shutil.copy2(source, destination)
        if extra_document:
            name, body = extra_document
            relative = f"inputs/{digest(body)[:12]}-{name}"
            destination = within(target, relative)
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(body)
            brief.inputs = list(dict.fromkeys([*brief.inputs, relative]))
        write_json(target / "brief.json", brief)
        shutil.copytree(source_run / "01_scope", target / "01_scope")
        (target / "recordings").mkdir(exist_ok=True)
        for path in (source_run / "recordings").glob("*.json"):
            if not re.fullmatch(r"[a-f0-9]{64}\.json", path.name):
                continue
            record = read_json(within(source_run, f"recordings/{path.name}"))
            if digest(canonical(record["response"])) != record["response_sha256"]:
                raise PipelineError("An inherited recording failed its integrity check.")
            record["original_request_count"] = record.get("request_count", 0)
            record["request_count"] = 0  # Cached calls do not consume a new run's request budget.
            record["inherited_from"] = source_run.name
            write_json(target / "recordings" / path.name, record)
        manifest = read_record(target / "manifest.json", RunManifest)
        manifest.brief_sha256 = digest(canonical(brief.model_dump()))
        manifest.derived_from, manifest.entry_stage = source_run.name, "02_discover"
        snapshot = "reviews/inherited-scope"
        for relative in scope_review.after_hashes:
            destination = within(target, f"{snapshot}/{relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(within(target, relative), destination)
        manifest.reviews = [ReviewDecision(
            generation=1, round=0, stage="01_scope", approved_at=scope_review.approved_at,
            before_hashes=scope_review.after_hashes, after_hashes=scope_review.after_hashes,
            snapshot=snapshot, inherited_from=source_run.name,
        )]
        write_json(target / "manifest.json", manifest)
        write_json(target / "factory/inherited-scope.json", {
            "source_run": source_run.name, "source_implementation": original.implementation_sha256,
            "inherited_approval": scope_review.model_dump(), "extra_document": extra_document[0] if extra_document else None,
            "note": "Scope approval inherited; request counts reset only because this is an explicit new run. Cached responses are reused without external requests.",
        })
        return target
    except Exception:
        shutil.rmtree(target)
        raise


class Runtime:
    def __new__(cls, workspace: Path, run: Path):
        if cls is Runtime:
            from .compat import legacy_runtime, pinned_version
            if pinned_version(run):
                return legacy_runtime(workspace, run)
        return super().__new__(cls)

    def __init__(self, workspace: Path, run: Path):
        self.workspace, self.run = workspace.resolve(), run.resolve()
        self.manifest = read_record(run / "manifest.json", RunManifest)
        if self.manifest.implementation_sha256 and self.manifest.implementation_sha256 != implementation_hash():
            raise PipelineError("No trusted runtime is bundled for this implementation. Restore its version or create a guarded copy.")
        self.brief = read_record(run / "brief.json", ResearchBrief)
        if self.manifest.brief_sha256 and digest(canonical(self.brief.model_dump())) != (
            self.manifest.brief_sha256
        ):
            raise PipelineError("The snapshotted brief changed. Start a new run for a new brief.")
        client = None
        if self.manifest.mode == "demo":
            if self.manifest.fixture not in {"architecture", "urban-trees"}:
                raise PipelineError("Unknown fixture.")
            client = FixtureClient(workspace / "fixtures" / f"{self.manifest.fixture}.json")
        elif self.manifest.mode == "live":
            client = LiveClient(self.manifest)
        self.recorder = Recorder(run, self.manifest, self.save, client)

    def save(self) -> None:
        write_json(self.run / "manifest.json", self.manifest)

    def path(self, relative: str) -> Path:
        return within(self.run, relative)

    def prepare(self, stage: str, round_: int) -> dict:
        self.check_upstream(stage)
        # A follow-up discovery pass replaces its dependent outputs. Preserve all history.
        index = STAGES.index(stage)
        existing = [self.run / name for name in STAGES[index:] if (self.run / name).exists()]
        if existing:
            archive = self.run / "history" / f"{self.manifest.generation}-{uuid.uuid4().hex[:8]}"
            for directory in existing:
                target = archive / directory.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(directory), target)
        (self.run / stage).mkdir(parents=True, exist_ok=True)
        self.manifest.status = "running"
        self.manifest.pending_stage = stage
        self.manifest.round = round_
        self.manifest.error = None
        transcript = self.path(
            f"factory/{self.manifest.generation}/{round_}-{stage}.execution.json"
        )
        frozen = transcript.with_name(f"{round_}-{stage}.json")
        if self.manifest.mode == "replay":
            if not transcript.exists() or not frozen.exists():
                raise PipelineError("Strict replay is missing a frozen stage or execution transcript.")
            self.manifest.replay_budget = read_json(transcript)["before"]
        else:
            write_json(transcript, {"before": self.budget_counts()})
        self.save()
        return bundle(self.workspace, self.run, self.manifest.generation, round_, stage)

    def budget_counts(self) -> dict[str, int]:
        return {field: self.request_count(field) for field in (
            "model_requests", "search_requests", "fetch_requests"
        )}

    def request_count(self, field: str) -> int:
        if self.manifest.mode == "replay":
            return self.manifest.replay_budget.get(field, 0)
        return getattr(self.manifest.usage, field)

    def model(self, stage: str, instructions: dict, task: str, schema, validator=None,
              retry_hint: str = ""):
        prompt = messages(instructions, self.run, task, self.manifest.settings.limits.context_chars)
        return self.recorder.model(stage, prompt, schema, validator=validator,
                                   max_tokens=self.reply_budget(stage), retry_hint=retry_hint)

    def research_questions(self) -> int:
        """The approved Scope's subquestions plus the follow-up questions numbered since."""
        count = len(read_record(self.path("01_scope/plan.json"), ResearchPlan).subquestions)
        inventory = self.path("03_read/sources.json")
        if inventory.exists():
            count += len(read_record(inventory, SourceInventory).follow_ups)
        return count

    def reply_budget(self, stage: str) -> int:
        """Worked out when the stage calls the model, from files it has already approved.

        Follow-up questions are numbered partway through a run, so the count at creation would
        miss them. The approved files are unchanged by then, which keeps replay keys stable.
        """
        limits = self.manifest.settings.limits
        if stage not in SCALED_STAGES:
            return limits.max_output_tokens
        return output_token_budget(limits, stage, self.research_questions())

    def generate(self, stage: str, state: GraphState) -> dict:
        round_ = state.get("round", 0)
        self.manifest.semantic_round = state.get("semantic_round", 0)
        self.manifest.acquisition_round = state.get("acquisition_round", 0)
        instructions = self.prepare(stage, round_)
        getattr(self, stage[3:])(instructions, state)
        transcript = self.path(
            f"factory/{self.manifest.generation}/{round_}-{stage}.execution.json"
        )
        execution = read_json(transcript)
        if self.manifest.mode == "replay":
            self.manifest.replay_budget = execution["after"]
        else:
            execution["after"] = self.budget_counts()
            write_json(transcript, execution)
        self.render_stage(stage)
        self.manifest.initial_hashes = self.hashes(stage)
        self.manifest.pending_stage = stage
        self.manifest.status = "awaiting_review"
        self.save()
        return {"pending_stage": stage}

    def scope(self, instructions: dict, state: GraphState) -> None:
        result = self.model("01_scope", instructions,
                            "Create at most three web search queries and a research plan.", ResearchPlan)
        write_json(self.path("01_scope/plan.json"), result)

    def discover(self, instructions: dict, state: GraphState) -> None:
        plan = read_record(self.path("01_scope/plan.json"), ResearchPlan)
        prior = self.latest_review("03_read") if state.get("round", 0) else None
        inventory = read_record(self.path(f"{prior.snapshot}/03_read/sources.json"), SourceInventory) if prior else (
            SourceInventory(sources=[], queries=[])
        )
        limits = self.manifest.settings.limits
        pool = {source.id: source for source in inventory.candidates}
        processed = {source.id for source in inventory.sources}
        for relative in self.brief.inputs:
            path = self.path(relative)
            source = Source(id=source_id(relative), title=path.name.split("-", 1)[-1],
                            kind="local", location=relative)
            if source.id not in processed:
                pool.setdefault(source.id, source)
        queries = state.get("followup_queries") if state.get("round", 0) else plan.queries
        if state.get("round", 0) and state.get("query_purpose") == "follow_up":
            asked = {item.question for item in inventory.follow_ups}
            for query in dict.fromkeys(queries or []):
                if query not in asked:
                    inventory.follow_ups.append(FollowUp(
                        id=f"F{len(inventory.follow_ups) + 1}", question=query,
                        raised_in_round=state["round"] - 1))
        for query in queries or []:
            try:
                response = self.recorder.search(query)
            except PipelineError as exc:
                if "search request limit" in str(exc):
                    inventory.notes.append("Search request limit reached; additional queries were omitted.")
                    break
                raise
            if query not in inventory.queries:
                inventory.queries.append(query)
            for item in response.get("organic_results", []):
                try:
                    url = canonical_url(item["link"])
                except (KeyError, PipelineError, ValueError):
                    continue
                source = Source(id=source_id(url), title=item.get("title", url), kind="web",
                                location=url, snippet=item.get("snippet", ""),
                                discovery_queries=[query])
                if source.id in processed:
                    continue
                if source.id in pool:
                    if query not in pool[source.id].discovery_queries:
                        pool[source.id].discovery_queries.append(query)
                else:
                    pool[source.id] = source
        locals_ = [source for source in pool.values() if source.kind == "local"]
        web = [source for source in pool.values() if source.kind == "web"]
        if prior:
            reserve_ids = {source.id for source in inventory.candidates}
            web = rank_followup([s for s in web if s.id not in reserve_ids],
                                [s for s in web if s.id in reserve_ids],
                                queries or [], inventory.sources, limits.candidate_pool)
        else:
            web = rank_candidates(web, plan.question, limits.candidate_pool)
        candidates = (locals_ + web)[:max(0, limits.candidate_pool - len(inventory.sources))]
        if not prior:
            inventory.sources, candidates = select_initial(candidates, limits.target_sources)
        inventory.candidates = candidates
        if len(self.brief.inputs) > limits.sources:
            inventory.notes.append("Some local inputs were omitted by the source limit.")
        write_json(self.path("02_discover/sources.json"), inventory)

    def read(self, instructions: dict, state: GraphState) -> None:
        inventory = read_record(self.path("02_discover/sources.json"), SourceInventory)
        limits = self.manifest.settings.limits
        self.validate_inventory(inventory)
        target = min(state.get("desired_usable_sources", limits.target_sources), limits.sources)
        prior = self.latest_review("03_read") if state.get("round", 0) else None
        queue = [*inventory.sources, *inventory.candidates]
        listed = {source.id for source in inventory.sources}
        reserves = {source.id for source in inventory.candidates}
        catalog, seen = [], set()
        inventory.sources = catalog
        for source in queue:
            if source.id in seen:
                continue
            if len(catalog) >= limits.sources:
                break
            if prior and source.status != "discovered":
                if source.status in {"read", "partial"}:
                    saved = self.path(f"{prior.snapshot}/03_read/texts/{source.id}.md")
                    write_text(self.path(f"03_read/texts/{source.id}.md"), saved.read_text())
                catalog.append(source)
                seen.add(source.id)
                continue
            if source.id in reserves and any(item.status in {"read", "partial"} and same_work(source, item)
                                             for item in catalog):
                continue  # A copy of a work already read stays in reserve and costs no download.
            before_fetch = self.manifest.usage.fetch_requests
            try:
                if source.kind == "local":
                    if not source.location.startswith("inputs/"):
                        raise PipelineError("Local sources must be snapshotted inputs.")
                    path = self.path(source.location)
                    body, content_type = path.read_bytes(), content_type_for(path)
                    source.retrieved_at = self.manifest.started_at
                else:
                    fetched = self.recorder.fetch(canonical_url(source.location))
                    body = base64.b64decode(fetched["body"])
                    content_type = fetched["content_type"]
                    source.retrieved_at = fetched["retrieved_at"]
                source.content_sha256 = digest(body)
                raw = self.path(f"03_read/raw/{source.id}.bin")
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(body)
                segments = extract(body, content_type, source.location)
                text = "\n\n".join(f"<!-- segment:{s.id} -->\n{s.text}" for s in segments)
                write_text(self.path(f"03_read/texts/{source.id}.md"), text + "\n")
                source.status, source.note = "read", ""
                source.http_status, source.failure_kind = None, None
            except FetchBudgetExceeded:
                inventory.notes.append("Download-attempt budget exhausted; remaining candidates were not downloaded.")
                break
            except (PipelineError, OSError) as exc:
                source.status, source.failure_kind, source.http_status = classify_failure(exc)
                source.note = safe_error(exc)
            source.attempts += self.manifest.usage.fetch_requests - before_fetch
            if source.id not in {item.id for item in read_record(self.path("02_discover/sources.json"), SourceInventory).sources}:
                replaced = next((item for item in catalog if item.status not in {"read", "partial"}
                                 and item.id not in {r["source_id"] for r in inventory.replacements}), None)
                inventory.replacements.append({"source_id": replaced.id if replaced else "",
                                               "replacement_id": source.id,
                                               "reason": replaced.note if replaced else "Additional coverage candidate"})
            catalog.append(source)
            seen.add(source.id)
            inventory.candidates = [item for item in queue if item.id not in seen]
            inventory.notes = list(dict.fromkeys(inventory.notes))
            write_json(self.path("03_read/sources.json"), inventory)
            self.refresh_documents(target)
            coverage = read_record(self.path("03_read/coverage.json"), CoverageAssessment)
            # Every approved source is tried, so a source the reviewer adds is read as well as the
            # others, not instead of one. Reserves are read only while coverage falls short.
            # A follow-up also aims for one source per query, without raising the approval target.
            if (coverage.sufficient and coverage.usable_sources >= state.get("reading_goal", 0)
                    and listed <= seen):
                break
        inventory.candidates = [item for item in queue if item.id not in seen]
        inventory.notes = list(dict.fromkeys(inventory.notes))
        write_json(self.path("03_read/sources.json"), inventory)
        self.refresh_documents(target)

    def refresh_documents(self, target: int | None = None) -> Documents:
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        self.validate_inventory(inventory)
        plan = read_record(self.path("01_scope/plan.json"), ResearchPlan)
        limits = self.manifest.settings.limits
        texts: dict[str, list[Segment]] = {}
        content_hashes = {}
        for source in inventory.sources:
            if source.status not in {"read", "partial", "duplicate"}:
                continue
            text = self.path(f"03_read/texts/{source.id}.md").read_text()
            matches = re.findall(r"<!-- segment:(p\d+-b\d+) -->\s*\n(.*?)(?=\n\s*<!-- segment:|\Z)",
                                 text, flags=re.S)
            segments = [Segment(id=id_, text=value.strip()) for id_, value in matches]
            if not segments or len({s.id for s in segments}) != len(segments):
                raise PipelineError("Source Markdown needs unique <!-- segment:pN-bN --> markers.")
            source.total_segments = len(segments)
            source.text_sha256 = digest(canonical([segment.text for segment in segments]))
            if source.text_sha256 in content_hashes:
                source.status, source.failure_kind = "duplicate", "duplicate_content"
                source.duplicate_of = content_hashes[source.text_sha256]
                source.note = f"Duplicate normalized content of {source.duplicate_of}; does not count toward coverage."
                source.selected_segments = 0
                continue
            content_hashes[source.text_sha256] = source.id
            full_text = " ".join(segment.text for segment in segments)
            source.prose_chars = prose_chars(full_text)
            source.topic_words_found, source.topic_words = (
                topic_match(source.title, source.snippet, source.location, full_text)
                if source.kind == "web" else (0, 0))
            # Documents the user supplied and authored fixtures count at any length, and a
            # fixture's synthetic search preview says nothing about its text.
            authored = source.kind == "local" or bool(self.manifest.fixture)
            if not authored and off_topic(source.topic_words_found, source.topic_words):
                source.quality = "off_topic"
            elif authored or source.prose_chars >= limits.min_source_prose:
                source.quality = "ok"
            else:
                source.quality = "thin"
            unknown = set(source.pinned_segments) - {segment.id for segment in segments}
            if unknown:
                raise PipelineError(f"{source.id} pins unknown segments: {', '.join(sorted(unknown))}.")
            texts[source.id] = segments
        previous_evidence = self.previous_evidence()
        read = [source for source in inventory.sources if source.id in texts]
        # Approved quotations must stay available, or a follow-up could not validate them.
        keep = {source.id: {*source.pinned_segments, *(
            item.segment_id for item in previous_evidence.items if item.source_id == source.id
        )} for source in read}
        room = (limits.context_chars - EVIDENCE_OVERHEAD - len(canonical(plan.model_dump()))
                - len(canonical(previous_evidence.model_dump()))
                - sum(SOURCE_OVERHEAD + len(canonical(source.title)) * 2 for source in read))
        selection = select_text(texts, plan.question, room, limits.source_chars, prompt_chars, keep)
        documents = []
        for source in read:
            omitted = len(texts[source.id]) - len(selection[source.id])
            source.status = "partial" if omitted else "read"
            source.selected_segments = len(selection[source.id])
            source.duplicate_of, source.failure_kind = None, None
            source.note = f"{omitted} segments omitted by lexical context selection." if omitted else ""
            documents.append(Document(source=source, segments=selection[source.id], omitted_segments=omitted))
        result = Documents(documents=documents)
        write_json(self.path("03_read/documents.json"), result)
        write_json(self.path("03_read/sources.json"), inventory)
        coverage_path = self.path("03_read/coverage.json")
        previous = read_record(coverage_path, CoverageAssessment) if coverage_path.exists() else None
        coverage = assess_coverage(inventory, result, limits,
                                   target or (previous.target_sources if previous else
                                              limits.target_sources),
                                   self.request_count("fetch_requests"), previous,
                                   synthetic=bool(self.manifest.fixture))
        write_json(coverage_path, coverage)
        return result

    def validate_inventory(self, inventory: SourceInventory) -> None:
        limits = self.manifest.settings.limits
        if len(inventory.sources) > limits.sources or len(inventory.sources) + len(inventory.candidates) > limits.candidate_pool:
            raise PipelineError("Source or candidate limit exceeded.")
        numbers = [f"F{n + 1}" for n in range(len(inventory.follow_ups))]
        if [item.id for item in inventory.follow_ups] != numbers:
            raise PipelineError("The program numbers follow-up questions F1, F2…; keep their IDs.")
        all_sources = [*inventory.sources, *inventory.candidates]
        if len({source.id for source in all_sources}) != len(all_sources):
            raise PipelineError("Source IDs must be unique across selected and reserve candidates.")
        for source in all_sources:
            if source.kind == "web":
                if source.id != source_id(canonical_url(source.location)):
                    raise PipelineError("A web source ID must match its canonical URL.")
            elif source.location not in self.brief.inputs or source.id != source_id(source.location):
                raise PipelineError("Local source must be one of this run's explicit inputs.")

    def can_find_more(self) -> bool:
        limits = self.manifest.settings.limits
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        return (self.manifest.acquisition_round < limits.acquisition_rounds
                and self.request_count("fetch_requests") < limits.fetch_requests
                and len(inventory.sources) < limits.sources
                and (bool(inventory.candidates) or self.request_count("search_requests") < limits.search_requests))

    def require_coverage_decision(self) -> None:
        coverage = read_record(self.path("03_read/coverage.json"), CoverageAssessment)
        if coverage.decision == "find_more":
            if not self.can_find_more():
                raise PipelineError("No source-recovery round or download/search budget remains. Add a document or review limited coverage.")
        elif not (coverage.usable_sources or coverage.thin_sources or coverage.off_topic_sources):
            raise PipelineError("No usable source text exists. Add a document or find replacements before Evidence.")
        elif not coverage.sufficient and (coverage.decision != "continue_limited" or not coverage.reason.strip()):
            raise PipelineError("Coverage is below target. Find replacements, add a document, or explicitly accept limited coverage with a reason.")

    def review_coverage(self, decision: str, reason: str = "", expected_signature: str | None = None) -> None:
        if self.manifest.status != "awaiting_review" or self.manifest.pending_stage != "03_read":
            raise PipelineError("Coverage decisions apply only at Read review.")
        self.validate("03_read")
        path = self.path("03_read/coverage.json")
        coverage = read_record(path, CoverageAssessment)
        if expected_signature is not None and expected_signature != coverage.assessment_signature:
            raise PipelineError("Source coverage changed. Inspect it again before recording a decision.")
        if decision == "find_more" and not self.can_find_more():
            raise PipelineError("No recovery round or download/search budget remains.")
        readable = coverage.usable_sources + coverage.thin_sources + coverage.off_topic_sources
        if decision == "continue_limited" and (not readable or not reason.strip()):
            raise PipelineError("At least one usable document and a reason are required to accept limited coverage.")
        data = coverage.model_dump()
        data.update(decision=decision, reason=reason.strip())
        write_json(path, CoverageAssessment.model_validate(data))

    def previous_evidence(self) -> EvidenceSet:
        event = next((r for r in reversed(self.manifest.reviews)
                      if r.generation == self.manifest.generation and r.round < self.manifest.round
                      and r.stage == "04_evidence"), None)
        if not event:
            return EvidenceSet(items=[], gaps=[], followup_queries=[])
        relative = "04_evidence/evidence.json"
        snapshot = self.path(f"{event.snapshot}/{relative}")
        if digest(snapshot.read_bytes()) != event.after_hashes.get(relative):
            raise PipelineError("Previous approved evidence snapshot failed its integrity check.")
        return read_record(snapshot, EvidenceSet)

    def evidence(self, instructions: dict, state: GraphState) -> None:
        documents = read_record(self.path("03_read/documents.json"), Documents)
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        follow_ups = inventory.follow_ups
        previous = self.previous_evidence()
        problems = evidence_issues(previous, documents)
        if problems:
            raise PipelineError("Previously approved evidence no longer matches: " + "; ".join(problems))
        passages = passages_for(documents)
        passages.passages = [p for p in passages.passages if not any(
            item.source_id == p.source_id and item.segment_id == p.segment_id and
            item.excerpt in p.text for item in previous.items)]
        write_json(self.path("04_evidence/passage_index.json"), passages)
        groups = group_passages(documents, passages, follow_ups)
        write_json(self.path("04_evidence/passages.json"), groups)
        write_json(self.path("04_evidence/previous_evidence.json"), previous)
        write_json(self.path("04_evidence/follow_ups.json"), FollowUps(follow_ups=follow_ups))
        open_ids = [item.id for item in follow_ups]
        answering = (f"follow_ups.json lists follow-up questions {', '.join(open_ids)} from an "
                     "earlier Evidence review; found_for in passages.json marks the sources their searches "
                     "found. Prefer passages that answer them. For each selection, list in answers "
                     "the follow-up IDs the passage helps answer, or [] if it answers none. "
                     ) if open_ids else "No follow-up question is open: leave answers empty. "
        # Each source the reviewer picked must be quoted at least once, in addition to the usual six,
        # unless Read found its text off topic or an earlier review released it.
        quoted = {item.source_id for item in previous.items}
        offered = {passage.source_id for passage in passages.passages}
        required = [source.id for source in binding_picks(inventory, previous)
                    if source.id in offered and source.id not in quoted][:MAX_SELECTIONS]
        limit = min(MAX_SELECTIONS, SELECTIONS + len(required))
        picks = (f"The reviewer picked {', '.join(required)} (reviewer_pick in passages.json): "
                 "select at least one passage from each, the one that bears most directly on the "
                 "question. If none of a pick's passages bears on the question, list it in "
                 "unusable_picks with the reason instead of quoting it. ") if required else ""
        result = self.model("04_evidence", instructions,
                            f"Interpret up to {limit if required else 'six'} NEW passages by their "
                            f"passage_id. Give each a title: a plain-English phrase of about 12 words "
                            "or fewer saying what the passage shows, in your own words, not a quote. "
                            f"{picks}{answering}Do not generate quotations, "
                            "source IDs, segment IDs, or evidence IDs: Python supplies these. Prior approved "
                            "records are preserved unchanged. Identify gaps and at most two follow-up queries.",
                            EvidenceSelections,
                            lambda value: selection_issues(value, passages, required, limit,
                                                           open_ids))
        evidence = resolve_selections(result, passages, previous)
        if self.manifest.semantic_round >= self.manifest.settings.limits.followup_rounds:
            evidence.gaps += [f"Unperformed follow-up suggestion: {q}" for q in evidence.followup_queries]
            evidence.followup_queries = []
        write_json(self.path("04_evidence/evidence.json"), evidence)

    def draft(self, instructions: dict, state: GraphState) -> None:
        evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        if not evidence.items:
            markdown, _ = provenance(empty_report(self.brief.question, evidence), evidence, inventory,
                                     prefix="../")
            write_text(self.path("05_draft/draft.md"), markdown)
            return
        # Every binding reviewer pick (it has approved evidence) is cited at least once.
        required = [source.id for source in binding_picks(inventory, evidence)
                    if any(item.source_id == source.id for item in evidence.items)]
        picks = (" The reviewer picked these sources; put at least one evidence item from each in "
                 "evidence_ids: "
                 + "; ".join(f"{sid} ({', '.join(i.id for i in evidence.items if i.source_id == sid)})"
                             for sid in required) + ".") if required else ""
        # A follow-up question the relay searched again for reaches the report if it was answered.
        answered = {item.id: [e.id for e in evidence.items if item.id in e.answers]
                    for item in inventory.follow_ups}
        answered = {fid: ids for fid, ids in answered.items() if ids}
        picks += (" Follow-up questions (follow_ups.json) have approved answers; put at least one "
                  "evidence item for each in evidence_ids: " + "; ".join(
                      f"{fid} ({', '.join(ids)})" for fid, ids in answered.items()) + "."
                  ) if answered else ""
        result = self.model("05_draft", instructions,
                            "Compose a qualified main claim, focused supporting paragraphs, and a conclusion "
                            "using only approved evidence. Return plain prose in separate schema fields, with "
                            "evidence_ids on EVERY claim/paragraph/conclusion. No Markdown or bibliography; "
                            "Python renders those. Attribute self-reports, label inference, expose gaps. "
                            "Use disagreements only for conflicting evidence; keep below roughly 800 words."
                            + picks,
                            ReportComposition,
                            lambda value: composition_issues(value, evidence, required,
                                                             list(answered)),
                            retry_hint=DRAFT_RETRY_HINT)
        markdown, _ = provenance(compose(result, evidence), evidence, inventory, prefix="../")
        write_json(self.path("05_draft/composition.json"), result)
        write_text(self.path("05_draft/draft.md"), markdown)

    def verify(self, instructions: dict, state: GraphState) -> None:
        semantic = self.model("06_verify", instructions,
                              "Review whether cited evidence actually supports each draft finding. Flag "
                              "overstatement, missing citations, contradictions, and unacknowledged gaps. "
                              "This review is advisory, not proof of truth.", SemanticReview)
        evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
        docs = read_record(self.path("03_read/documents.json"), Documents)
        draft = self.path("05_draft/draft.md").read_text()
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        limitations = list(evidence.gaps) + inventory.notes
        limitations += [f"{s.id}: {s.note}" for s in inventory.sources if s.note]
        coverage = read_record(self.path("03_read/coverage.json"), CoverageAssessment)
        limitations += coverage.issues
        if not coverage.sufficient:
            limitations.append(f"Limited source coverage explicitly accepted: {coverage.reason}")
        cited = set(CITATION.findall(draft))
        # An off-topic pick is already named in the coverage issues above.
        released = {item.source_id: item for item in evidence.released_picks}
        binding = {source.id for source in binding_picks(inventory, evidence)}
        for source in inventory.sources:
            ids = {item.id for item in evidence.items if item.source_id == source.id}
            if source.reviewer_pick and source.id in released:
                limitations.append(f"Reviewer pick {source.title} ({source.id}) was released at "
                                   f"Evidence: {released[source.id].reason}")
            elif source.id in binding and not ids & cited:
                limitations.append(f"Reviewer pick {source.title} ({source.id}) is not cited in the report.")
        for item in inventory.follow_ups:
            ids = [record.id for record in evidence.items if item.id in record.answers]
            if not ids:
                limitations.append(f"Follow-up question {item.id} has no approved answer: "
                                   f"{item.question}")
            elif not set(ids) & cited:
                limitations.append(f"Follow-up question {item.id} is answered by {', '.join(ids)}, "
                                   "but the report cites none of them.")
        limitations.append("Source-count and origin checks are baselines; relevance and evidential support require review.")
        if not docs.documents:
            limitations.append("No usable source text was available; the research question remains unanswered.")
        if self.manifest.fixture:
            limitations.append("Scripted offline fixture with synthetic teaching sources; no fresh research.")
        audit = Audit(
            mechanical_issues=report_issues(draft, evidence, docs), semantic_review=semantic,
            citation_count=len(CITATION.findall(draft)), evidence_count=len(evidence.items),
            limitations=limitations,
        )
        write_json(self.path("06_verify/audit.json"), audit)

    def authoritative(self, stage: str) -> list[Path]:
        names = {
            "01_scope": ["plan.json"], "02_discover": ["sources.json"],
            "03_read": ["sources.json", "coverage.json"], "04_evidence": ["evidence.json"],
            "05_draft": ["draft.md"], "06_verify": ["audit.json"],
        }
        paths = [self.path(f"{stage}/{name}") for name in names[stage]]
        if stage == "03_read":
            paths += sorted(self.path("03_read/texts").glob("*.md"))
        return paths

    def hashes(self, stage: str) -> dict[str, str]:
        return {str(path.relative_to(self.run)): digest(path.read_bytes())
                for path in self.authoritative(stage) if path.exists()}

    def latest_review(self, stage: str) -> ReviewDecision | None:
        return next((review for review in reversed(self.manifest.reviews) if review.stage == stage), None)

    def check_upstream(self, stage: str) -> None:
        for earlier in STAGES[:STAGES.index(stage)]:
            review = self.latest_review(earlier)
            if review and self.hashes(earlier) != review.after_hashes:
                raise PipelineError(f"Approved files in {earlier} changed. Rerun from {earlier} to review them.")

    def validate(self, stage: str) -> None:
        if stage == "01_scope":
            read_record(self.path("01_scope/plan.json"), ResearchPlan)
        elif stage == "02_discover":
            inventory = read_record(self.path("02_discover/sources.json"), SourceInventory)
            self.validate_inventory(inventory)
        elif stage == "03_read":
            self.refresh_documents()
        elif stage == "04_evidence":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.path("03_read/documents.json"), Documents)
            inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
            problems = (evidence_issues(evidence, docs) + answer_issues(evidence, inventory.follow_ups)
                        + evidence_title_issues(evidence) + non_answer_issues(evidence)
                        + pick_issues(evidence, inventory))
            if problems:
                raise PipelineError("; ".join(problems))
        elif stage == "05_draft":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.path("03_read/documents.json"), Documents)
            path = self.path("05_draft/draft.md")
            problems = report_issues(path.read_text(), evidence, docs)
            if problems:
                raise PipelineError("Report checks failed: " + "; ".join(problems))
            inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
            refreshed, _ = provenance(path.read_text(), evidence, inventory, prefix="../")
            write_text(path, refreshed)
        else:
            audit = read_record(self.path("06_verify/audit.json"), Audit)
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.path("03_read/documents.json"), Documents)
            problems = report_issues(self.path("05_draft/draft.md").read_text(), evidence, docs)
            audit.mechanical_issues = problems
            write_json(self.path("06_verify/audit.json"), audit)
            if problems:
                raise PipelineError("Citation checks failed: " + "; ".join(problems) +
                                    ". Rerun from 05 to correct the draft, or 04 to correct evidence.")

    def approve(self, stage: str, round_: int) -> None:
        self.check_upstream(stage)
        if self.manifest.mode == "replay":
            source_run = Path(self.manifest.replay_source or "")
            original = read_record(source_run / "manifest.json", RunManifest)
            event = next((r for r in reversed(original.reviews)
                          if r.generation == self.manifest.replay_generation
                          and r.round == round_ and r.stage == stage), None)
            if event is None:
                raise PipelineError("Strict replay is missing a recorded review decision.")
            for relative in set(self.hashes(stage)) - set(event.after_hashes):
                self.path(relative).unlink()
            for relative, expected in event.after_hashes.items():
                source = within(source_run, f"{event.snapshot}/{relative}")
                if digest(source.read_bytes()) != expected:
                    raise PipelineError("A saved human-review snapshot failed its integrity check.")
                write_text(self.path(relative), source.read_text())
        self.validate(stage)
        if stage == "03_read":
            self.require_coverage_decision()
        snapshot = f"reviews/{self.manifest.generation}-{round_}-{stage}"
        hashes = self.hashes(stage)
        for relative in hashes:
            target = self.path(f"{snapshot}/{relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.path(relative), target)
        self.manifest.reviews.append(ReviewDecision(
            generation=self.manifest.generation, round=round_, stage=stage,
            approved_at=now(), before_hashes=self.manifest.initial_hashes,
            after_hashes=hashes, snapshot=snapshot,
        ))
        self.render_stage(stage)
        self.manifest.pending_stage = None
        self.manifest.status = "running"
        self.save()

    def review_node(self, stage: str, state: GraphState) -> dict:
        # interrupt is first: everything below it executes only after explicit resume.
        decision = interrupt({"stage": stage, "run_id": self.manifest.run_id,
                              "files": [str(p.relative_to(self.run)) for p in self.authoritative(stage)]})
        if decision != {"action": "approve"}:
            raise PipelineError("Unsupported review decision.")
        round_ = state.get("round", 0)
        self.approve(stage, round_)
        limits = self.manifest.settings.limits
        if stage == "03_read":
            coverage = read_record(self.path("03_read/coverage.json"), CoverageAssessment)
            if coverage.decision == "find_more":
                plan = read_record(self.path("01_scope/plan.json"), ResearchPlan)
                inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
                queries = [] if inventory.candidates else [
                    f"{plan.question} primary sources original documentation",
                    f"{plan.question} research institutional history",
                ]
                return {"next_stage": "02_discover", "round": round_ + 1,
                        "query_purpose": "coverage",
                        "acquisition_round": self.manifest.acquisition_round + 1,
                        "desired_usable_sources": min(limits.sources, max(
                            limits.target_sources, coverage.usable_sources + 1)),
                        "followup_queries": queries}
        if stage == "04_evidence":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
            if evidence.followup_queries and self.manifest.semantic_round < limits.followup_rounds and (
                len(inventory.sources) < limits.sources
            ) and self.request_count("search_requests") < limits.search_requests and (
                self.request_count("fetch_requests") < limits.fetch_requests
            ):
                usable = read_record(self.path("03_read/coverage.json"), CoverageAssessment).usable_sources
                return {"next_stage": "02_discover", "round": round_ + 1,
                        "query_purpose": "follow_up",
                        "semantic_round": self.manifest.semantic_round + 1,
                        "desired_usable_sources": min(limits.sources, usable + 1),
                        "reading_goal": min(limits.sources, usable + len(evidence.followup_queries)),
                        "followup_queries": evidence.followup_queries}
        index = STAGES.index(stage)
        return {"next_stage": STAGES[index + 1] if index < 5 else "export"}

    def render_stage(self, stage: str) -> None:
        if stage == "01_scope":
            plan = read_record(self.path("01_scope/plan.json"), ResearchPlan)
            write_text(self.path("01_scope/plan.md"), f"# {plan.question}\n\n" +
                       "\n".join(f"- {q}" for q in plan.subquestions) +
                       "\n\n## Queries\n\n" + "\n".join(f"- {q}" for q in plan.queries) + "\n")
        elif stage == "04_evidence":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            follow_ups = read_record(self.path("03_read/sources.json"), SourceInventory).follow_ups
            lines = ["# Evidence table", "", "Edit evidence.json; this Markdown view is regenerated.", ""]
            if follow_ups:
                lines += ["Follow-up questions:", ""]
                lines += [f"- {follow_up_mark(item.id)} **{item.id}**: {item.question}"
                          for item in follow_ups] + [""]
            for item in evidence.items:
                # The heading stays the bare ID: links to this view use #e3 as their anchor.
                lines += [f"## {item.id}", ""]
                if item.title.strip():
                    lines += ["Title (a summary of what the quote shows, not a quote): "
                              + " ".join(item.title.split()), ""]
                lines += [f"**{item.kind}**: {item.claim}", ""]
                if item.answers:
                    lines += ["Answers follow-up " + ", ".join(
                        f"{follow_up_mark(fid)} {fid}" for fid in item.answers) + ".", ""]
                lines += [f"> {item.excerpt}", "", f"Source: [{item.source_id}]"
                          f"(../03_read/texts/{item.source_id}.md), segment `{item.segment_id}`.",
                          "", item.explanation, ""]
            write_text(self.path("04_evidence/evidence.md"), "\n".join(lines))

    def export(self, state: GraphState) -> dict:
        draft = self.path("05_draft/draft.md").read_text()
        evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        draft, trace = provenance(draft, evidence, inventory)
        write_json(self.path("traceability.json"), trace)
        audit = read_record(self.path("06_verify/audit.json"), Audit)
        banner = "> SCRIPTED OFFLINE FIXTURE — synthetic teaching sources; no fresh research.\n\n" \
            if self.manifest.fixture else ""
        report = banner + CITATION.sub(
            lambda match: f"[{match[1]}](04_evidence/evidence.md#{match[1].lower()})", draft
        )
        report += "\n## Pipeline audit\n\n" + audit.semantic_review.summary + "\n\n"
        report += "\n".join(f"- {issue.severity}: {issue.description}"
                            for issue in audit.semantic_review.issues) + "\n"
        report += "\n## Processing limitations\n\n" + "\n".join(f"- {x}" for x in audit.limitations)
        report += "\n\n[Source library](sources.md) · [Evidence](04_evidence/evidence.md) · " \
                  "[Audit](06_verify/audit.json)\n"
        write_text(self.path("report.md"), report)
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        lines = ["# Source library", "", "Search snippets were used only for discovery.", ""]
        for source in inventory.sources:
            label = source.title.replace("[", "\\[").replace("]", "\\]").replace("\n", " ")
            destination = quote(source.location, safe="/:?=&%#@+;,")
            lines += [f"## {source.id}: {source.title}", "", f"Original: [{label}]"
                      f"({destination})", "", f"Status: {source.status}. {source.note}", "",
                      f"Retrieved: {source.retrieved_at or 'not retrieved'}; "
                      f"SHA-256: `{source.content_sha256 or 'unavailable'}`.", ""]
            if self.path(f"03_read/texts/{source.id}.md").exists():
                lines += [f"[Normalized text](03_read/texts/{source.id}.md)", ""]
        write_text(self.path("sources.md"), "\n".join(lines))
        write_json(self.path("usage.json"), self.manifest.usage)
        self.manifest.status, self.manifest.pending_stage = "complete", None
        self.manifest.error = None
        self.save()
        return {}

    def graph(self, saver):
        graph = StateGraph(GraphState)
        for stage in STAGES:
            graph.add_node(stage, lambda state, name=stage: self.generate(name, state))
            review = f"review_{stage}"
            graph.add_node(review, lambda state, name=stage: self.review_node(name, state))
            graph.add_edge(stage, review)
            graph.add_conditional_edges(review, lambda state: state["next_stage"])
        graph.add_node("export", self.export)
        graph.add_edge("export", END)
        graph.add_conditional_edges(START, lambda state: state["entry_stage"])
        return graph.compile(checkpointer=saver)

    def execute(self, resume: bool = False, auto_approve: bool = False, retry: bool = False) -> None:
        if resume and self.manifest.pending_stage == "03_read" and self.manifest.mode != "replay":
            self.validate("03_read")
            self.require_coverage_decision()
        config = {"configurable": {"thread_id": f"{self.manifest.run_id}:{self.manifest.generation}"},
                  "recursion_limit": 100}
        # A real SQLite connection persists across CLI processes, not just this Python object.
        with sqlite3.connect(self.run / "checkpoints.sqlite", check_same_thread=False) as connection:
            graph = self.graph(SqliteSaver(connection))
            value = Command(resume={"action": "approve"}) if resume else (
                None if retry else {"entry_stage": self.manifest.entry_stage, "round": 0}
            )
            try:
                result = graph.invoke(value, config)
                if result.get("__interrupt__"):
                    self.manifest.status = "awaiting_review"
                    self.save()
                while auto_approve and self.manifest.status == "awaiting_review":
                    if self.manifest.pending_stage == "03_read":
                        self.validate("03_read")
                        coverage = read_record(self.path("03_read/coverage.json"), CoverageAssessment)
                        if self.manifest.mode != "replay" and not coverage.sufficient and coverage.decision == "pending":
                            break  # Automatic mode cannot silently accept sparse or empty coverage.
                    graph.invoke(Command(resume={"action": "approve"}), config)
            except Exception as exc:
                self.manifest.status, self.manifest.error = "failed", safe_error(exc)
                self.save()
                raise PipelineError(self.manifest.error) from exc


@contextmanager
def run_lock(run: Path):
    """Prevent two terminal commands from mutating the same local run."""
    import fcntl
    with (run / ".lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PipelineError("This run is already being used by another command.") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def rerun(workspace: Path, run: Path, stage: str, auto_approve: bool = False,
          max_model_calls: int | None = None, max_search_calls: int | None = None,
          *, max_output_tokens: int | None = None, max_fetch_calls: int | None = None,
          max_sources: int | None = None, target_sources: int | None = None,
          candidate_pool: int | None = None, output_token_ceiling: int | None = None) -> Runtime:
    from .compat import is_legacy, legacy_rerun, pinned_version
    if pinned_version(run):
        if output_token_ceiling is not None:
            raise PipelineError("This run uses a saved runtime that sends the same output-token "
                                "budget at every stage. Raise the output tokens per reply instead.")
        if is_legacy(run) and any(value is not None for value in (max_fetch_calls, max_sources, target_sources, candidate_pool)):
            raise PipelineError("Create a guarded copy before applying source-recovery settings to a legacy run.")
        return legacy_rerun(workspace, run, stage, auto_approve, max_model_calls, max_search_calls,
                            max_output_tokens=max_output_tokens, max_fetch_calls=max_fetch_calls,
                            max_sources=max_sources, target_sources=target_sources, candidate_pool=candidate_pool)
    runtime = Runtime(workspace, run)
    if runtime.manifest.mode == "replay":
        raise PipelineError("Replay runs are frozen. Rerun the original demo/live run to make changes.")
    runtime.check_upstream(stage)
    manifest = runtime.manifest
    previous = manifest.model_dump(mode="json")
    settings = manifest.settings.model_dump()
    for key, value in (("model_requests", max_model_calls), ("search_requests", max_search_calls),
                       ("max_output_tokens", max_output_tokens), ("fetch_requests", max_fetch_calls),
                       ("sources", max_sources), ("target_sources", target_sources), ("candidate_pool", candidate_pool),
                       ("output_token_ceiling", output_token_ceiling)):
        if value is not None:
            settings["limits"][key] = value
    updated = checked_settings(settings)
    for key in ("model_requests", "search_requests", "fetch_requests"):
        if getattr(updated.limits, key) < getattr(manifest.usage, key):
            raise PipelineError("Request caps cannot be lower than requests already used.")
    if updated.limits.target_sources > min(updated.limits.sources, updated.limits.candidate_pool):
        raise PipelineError("The usable-source target cannot exceed the source or candidate cap.")
    write_json(run / f"history/settings-before-{manifest.generation + 1}/manifest.json", previous)
    manifest.settings = updated
    manifest.generation += 1
    manifest.entry_stage, manifest.round = stage, 0
    manifest.acquisition_round, manifest.semantic_round = 0, 0
    manifest.pending_stage, manifest.error = None, None
    manifest.status = "running"
    # Remove final exports immediately: they no longer describe the active execution.
    archive = run / "history" / f"exports-before-{manifest.generation}"
    for filename in ("report.md", "sources.md", "usage.json", "traceability.json"):
        if (run / filename).exists():
            archive.mkdir(parents=True, exist_ok=True)
            shutil.move(str(run / filename), archive / filename)
    runtime.save()
    runtime.execute(auto_approve=auto_approve)
    return runtime


def replay(workspace: Path, source_run: Path) -> Runtime:
    from .compat import legacy_replay, pinned_version
    if pinned_version(source_run):
        return legacy_replay(workspace, source_run)
    original = read_record(source_run / "manifest.json", RunManifest)
    if original.status != "complete":
        raise PipelineError("Replay requires a completed run with saved review decisions.")
    if original.implementation_sha256 and original.implementation_sha256 != implementation_hash():
        raise PipelineError("Replay code differs from the recorded implementation. Restore that version.")
    if original.dependencies != dependency_versions():
        raise PipelineError("Replay environment differs from the recorded dependency versions.")
    run_id = now()[:10] + "-replay-" + uuid.uuid4().hex[:8]
    target = workspace / "runs" / run_id
    target.mkdir(parents=True)
    for name in ("inputs", "recordings", "environment"):
        if (source_run / name).exists():
            shutil.copytree(source_run / name, target / name)
    shutil.copy2(source_run / "brief.json", target / "brief.json")
    shutil.copytree(source_run / "factory" / str(original.generation), target / "factory" / "1")
    prior_reviews = []
    for stage in STAGES[:STAGES.index(original.entry_stage)]:
        shutil.copytree(source_run / stage, target / stage)
        review = next(r for r in reversed(original.reviews) if r.stage == stage)
        prior_reviews.append(review)
    manifest = RunManifest(
        schema_version=9, report_format=original.report_format, run_id=run_id, started_at=original.started_at, mode="replay", fixture=original.fixture,
        brief_sha256=original.brief_sha256,
        implementation_sha256=original.implementation_sha256,
        replay_source=str(source_run), replay_generation=original.generation,
        entry_stage=original.entry_stage, settings=original.settings,
        dependencies=dependency_versions(), reviews=prior_reviews,
    )
    write_json(target / "manifest.json", manifest)
    runtime = Runtime(workspace, target)
    with run_lock(target):
        runtime.execute(auto_approve=True)
    if runtime.manifest.status != "complete":
        raise PipelineError("Strict replay did not reach completion; inspect its saved review decisions.")
    return runtime
