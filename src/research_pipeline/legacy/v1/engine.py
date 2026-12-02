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

from .adapters import FixtureClient, LiveClient, Recorder, source_id
from .context import bundle, messages
from .models import (
    STAGES,
    Audit,
    Document,
    Documents,
    Draft,
    EvidenceSet,
    ResearchBrief,
    ResearchPlan,
    ReviewDecision,
    RunManifest,
    Segment,
    SemanticReview,
    Settings,
    Source,
    SourceInventory,
)
from .sources import canonical_url, content_type_for, extract, select_segments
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
from .validation import CITATION, citation_issues, evidence_issues


class GraphState(TypedDict, total=False):
    entry_stage: str
    pending_stage: str
    round: int
    followup_queries: list[str]
    next_stage: str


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


def make_run(workspace: Path, brief: ResearchBrief, mode: str, settings: Settings,
             inputs: list[Path] | None = None, fixture: str | None = None) -> Path:
    if mode not in {"demo", "live"}:
        raise PipelineError("New research must select demo or live mode.")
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
            run_id=run_id, started_at=now(), mode=mode, fixture=fixture,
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


class Runtime:
    def __init__(self, workspace: Path, run: Path):
        self.workspace, self.run = workspace.resolve(), run.resolve()
        self.manifest = read_record(run / "manifest.json", RunManifest)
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

    def model(self, stage: str, instructions: dict, task: str, schema):
        prompt = messages(instructions, self.run, task, self.manifest.settings.limits.context_chars)
        return self.recorder.model(stage, prompt, schema)

    def generate(self, stage: str, state: GraphState) -> dict:
        round_ = state.get("round", 0)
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
        previous = self.path("02_discover/sources.json")
        # prepare() archived the prior inventory. Recover it from the last approved snapshot.
        prior = self.latest_review("02_discover") if state.get("round", 0) else None
        if prior:
            previous = self.path(f"{prior.snapshot}/02_discover/sources.json")
        inventory = read_record(previous, SourceInventory) if previous.exists() else SourceInventory(
            sources=[], queries=[]
        )
        sources = {source.id: source for source in inventory.sources}
        limit = self.manifest.settings.limits.sources
        for relative in self.brief.inputs:
            path = self.path(relative)
            source = Source(id=source_id(relative), title=path.name.split("-", 1)[-1],
                            kind="local", location=relative)
            if len(sources) < limit:
                sources.setdefault(source.id, source)
        queries = state.get("followup_queries") if state.get("round", 0) else plan.queries
        for query in queries or []:
            if self.request_count("search_requests") >= self.manifest.settings.limits.search_requests:
                inventory.notes.append("Search request limit reached; additional queries were omitted.")
                break
            response = self.recorder.search(query)
            inventory.queries.append(query)
            for item in response.get("organic_results", []):
                try:
                    url = canonical_url(item["link"])
                except (KeyError, PipelineError, ValueError):
                    continue
                source = Source(id=source_id(url), title=item.get("title", url), kind="web",
                                location=url, snippet=item.get("snippet", ""))
                if len(sources) < limit:
                    sources.setdefault(source.id, source)
        inventory.sources = list(sources.values())
        if len(self.brief.inputs) > limit:
            inventory.notes.append("Some local inputs were omitted by the source limit.")
        write_json(self.path("02_discover/sources.json"), inventory)

    def read(self, instructions: dict, state: GraphState) -> None:
        inventory = read_record(self.path("02_discover/sources.json"), SourceInventory)
        if len(inventory.sources) > self.manifest.settings.limits.sources:
            raise PipelineError("Source inventory exceeds the configured source limit.")
        for source in inventory.sources:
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
            except (PipelineError, OSError) as exc:
                source.status, source.note = "failed", safe_error(exc)
        write_json(self.path("03_read/sources.json"), inventory)
        self.refresh_documents()

    def refresh_documents(self) -> Documents:
        inventory = read_record(self.path("03_read/sources.json"), SourceInventory)
        documents = []
        for source in inventory.sources:
            if source.status == "failed":
                continue
            text = self.path(f"03_read/texts/{source.id}.md").read_text()
            matches = re.findall(r"<!-- segment:(p\d+-b\d+) -->\s*\n(.*?)(?=\n\s*<!-- segment:|\Z)",
                                 text, flags=re.S)
            segments = [Segment(id=id_, text=value.strip()) for id_, value in matches]
            if not segments or len({s.id for s in segments}) != len(segments):
                raise PipelineError("Source Markdown needs unique <!-- segment:pN-bN --> markers.")
            plan = read_record(self.path("01_scope/plan.json"), ResearchPlan)
            selected = select_segments(segments, plan.question,
                                       self.manifest.settings.limits.source_chars)
            omitted = len(segments) - len(selected)
            source.status = "partial" if omitted else "read"
            source.note = f"{omitted} segments omitted by lexical context selection." if omitted else ""
            documents.append(Document(source=source, segments=selected, omitted_segments=omitted))
        result = Documents(documents=documents)
        write_json(self.path("03_read/documents.json"), result)
        write_json(self.path("03_read/sources.json"), inventory)
        return result

    def evidence(self, instructions: dict, state: GraphState) -> None:
        result = self.model("04_evidence", instructions,
                            "Extract supported evidence with exact short excerpts and existing source/segment "
                            "IDs. Use sequential IDs E1, E2, ... . Identify gaps and propose at most two "
                            "follow-up queries only when additional sources would help. Do not invent evidence.",
                            EvidenceSet)
        write_json(self.path("04_evidence/evidence.json"), result)

    def draft(self, instructions: dict, state: GraphState) -> None:
        result = self.model("05_draft", instructions,
                            "Write a concise research report (roughly 800 words or fewer). Use ## Summary, "
                            "## Findings, ## Disagreements, and ## Limitations and open questions. "
                            "Each finding bullet must cite [E1] style evidence IDs. Preserve supported/inference/"
                            "conflict distinctions. Use only supplied evidence. If none exists, say so.", Draft)
        write_text(self.path("05_draft/draft.md"), result.markdown)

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
        if not docs.documents:
            limitations.append("No usable source text was available; the research question remains unanswered.")
        if self.manifest.fixture:
            limitations.append("Scripted offline fixture with synthetic teaching sources; no fresh research.")
        audit = Audit(
            mechanical_issues=citation_issues(draft, evidence, docs), semantic_review=semantic,
            citation_count=len(CITATION.findall(draft)), evidence_count=len(evidence.items),
            limitations=limitations,
        )
        write_json(self.path("06_verify/audit.json"), audit)

    def authoritative(self, stage: str) -> list[Path]:
        names = {
            "01_scope": ["plan.json"], "02_discover": ["sources.json"],
            "03_read": ["sources.json"], "04_evidence": ["evidence.json"],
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
            if len(inventory.sources) > self.manifest.settings.limits.sources:
                raise PipelineError("Source limit exceeded.")
            if len({s.id for s in inventory.sources}) != len(inventory.sources):
                raise PipelineError("Source IDs must be unique.")
            for source in inventory.sources:
                if not re.fullmatch(r"S[0-9a-f]{12}", source.id):
                    raise PipelineError("Source IDs must use S followed by 12 lowercase hex digits.")
                if source.kind == "web":
                    canonical_url(source.location)
                elif source.location not in self.brief.inputs:
                    raise PipelineError("Local source must be one of this run's explicit inputs.")
        elif stage == "03_read":
            self.refresh_documents()
        elif stage == "04_evidence":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.path("03_read/documents.json"), Documents)
            problems = evidence_issues(evidence, docs)
            if problems:
                raise PipelineError("; ".join(problems))
        elif stage == "05_draft":
            if not self.path("05_draft/draft.md").read_text().strip():
                raise PipelineError("Draft is empty.")
        else:
            audit = read_record(self.path("06_verify/audit.json"), Audit)
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            docs = read_record(self.path("03_read/documents.json"), Documents)
            problems = citation_issues(self.path("05_draft/draft.md").read_text(), evidence, docs)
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
        if stage == "04_evidence":
            evidence = read_record(self.path("04_evidence/evidence.json"), EvidenceSet)
            inventory = read_record(self.path("02_discover/sources.json"), SourceInventory)
            limits = self.manifest.settings.limits
            if evidence.followup_queries and round_ < limits.followup_rounds and (
                len(inventory.sources) < limits.sources
            ) and self.request_count("search_requests") < limits.search_requests:
                return {"next_stage": "02_discover", "round": round_ + 1,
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
            lines = ["# Evidence table", "", "Edit evidence.json; this Markdown view is regenerated.", ""]
            for item in evidence.items:
                lines += [f"## {item.id}", "", f"**{item.kind}**: {item.claim}", "",
                          f"> {item.excerpt}", "", f"Source: [{item.source_id}]"
                          f"(../03_read/texts/{item.source_id}.md), segment `{item.segment_id}`.",
                          "", item.explanation, ""]
            write_text(self.path("04_evidence/evidence.md"), "\n".join(lines))

    def export(self, state: GraphState) -> dict:
        draft = self.path("05_draft/draft.md").read_text()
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
            if source.status != "failed":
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
          max_model_calls: int | None = None, max_search_calls: int | None = None) -> Runtime:
    runtime = Runtime(workspace, run)
    if runtime.manifest.mode == "replay":
        raise PipelineError("Replay runs are frozen. Rerun the original demo/live run to make changes.")
    runtime.check_upstream(stage)
    manifest = runtime.manifest
    manifest.generation += 1
    manifest.entry_stage, manifest.round = stage, 0
    manifest.pending_stage, manifest.error = None, None
    manifest.status = "running"
    if max_model_calls is not None:
        manifest.settings.limits.model_requests = max_model_calls
    if max_search_calls is not None:
        manifest.settings.limits.search_requests = max_search_calls
    # Remove final exports immediately: they no longer describe the active execution.
    archive = run / "history" / f"exports-before-{manifest.generation}"
    for filename in ("report.md", "sources.md", "usage.json"):
        if (run / filename).exists():
            archive.mkdir(parents=True, exist_ok=True)
            shutil.move(str(run / filename), archive / filename)
    runtime.save()
    runtime.execute(auto_approve=auto_approve)
    return runtime


def replay(workspace: Path, source_run: Path) -> Runtime:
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
        run_id=run_id, started_at=original.started_at, mode="replay", fixture=original.fixture,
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
    return runtime
