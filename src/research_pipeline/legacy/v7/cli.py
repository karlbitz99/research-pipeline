"""Small terminal commands that expose, rather than hide, the workflow."""

import os
from pathlib import Path
from typing import Annotated

import typer

from .compat import is_legacy
from .engine import Runtime, derive_run, make_run, run_lock, stage_name
from .engine import replay as replay_run
from .engine import rerun as rerun_stage
from .models import BASE_QUESTIONS, SCALED_STAGES, ResearchBrief, RunManifest, Settings
from .storage import PipelineError, read_json, read_record, safe_error, within

app = typer.Typer(no_args_is_help=True, help="Inspectable research with LangGraph + ICM.")


def workspace() -> Path:
    root = Path(os.environ.get("RESEARCH_WORKSPACE", Path.cwd())).expanduser().resolve()
    if not (root / "IDENTITY.md").is_file() or not (root / "stages").is_dir():
        raise PipelineError("Run from the project root, or set RESEARCH_WORKSPACE to that directory.")
    return root


def locate(root: Path, run_id: str) -> Path:
    if not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        raise PipelineError("Use the run ID printed by the CLI.")
    run = within(root / "runs", run_id)
    if not (run / "manifest.json").is_file():
        raise PipelineError("Run not found.")
    return run


def show(runtime: Runtime) -> None:
    manifest = runtime.manifest
    typer.echo(f"Run: {manifest.run_id}\nMode: {manifest.mode}\nStatus: {manifest.status}")
    if manifest.pending_stage:
        typer.echo(f"Stage: {manifest.pending_stage}")
        for path in runtime.authoritative(manifest.pending_stage):
            typer.echo(f"  {path}")
    if manifest.pending_stage in SCALED_STAGES and hasattr(runtime, "reply_budget"):
        limits = manifest.settings.limits
        try:  # A handoff being edited may not parse yet; the budget line is only a hint.
            budget, questions = runtime.reply_budget(manifest.pending_stage), runtime.research_questions()
            typer.echo(f"Reply budget: {budget:,} output tokens for {questions} research questions "
                       f"({limits.max_output_tokens:,} covers {BASE_QUESTIONS}; "
                       f"ceiling {limits.output_token_ceiling:,}).")
        except PipelineError:
            pass
    if manifest.status == "complete":
        typer.echo(f"Report: {runtime.run / 'report.md'}")
    else:
        typer.echo(f"Next: uv run --no-editable research review {manifest.run_id} --approve")
    coverage_path = runtime.run / "03_read/coverage.json"
    if manifest.pending_stage == "03_read" and coverage_path.exists():
        coverage = read_json(coverage_path)
        typer.echo(f"Coverage: {coverage['usable_sources']}/{coverage['target_sources']} usable sources.")
        if not coverage["sufficient"]:
            typer.echo("Choose --approve --find-more, --approve --accept-limited 'reason', or add a document with upgrade --input PATH.")
    if is_legacy(runtime.run):
        typer.echo(f"Version-pinned legacy run. Use research upgrade {manifest.run_id} for source guardrails.")


def fail(exc: Exception) -> None:
    typer.echo(f"Error: {safe_error(exc)}", err=True)
    raise typer.Exit(1)


@app.command()
def demo(
    topic: Annotated[str, typer.Option(help="architecture or urban-trees")] = "architecture",
    auto_approve: Annotated[bool, typer.Option(help="Explicitly approve every fixture stage")] = False,
    input: Annotated[list[Path] | None, typer.Option("--input", help="Optional local PDF/Markdown")] = None,
) -> None:
    """Run a scripted, synthetic teaching example without API keys or network calls."""
    try:
        root = workspace()
        if topic not in {"architecture", "urban-trees"}:
            raise PipelineError("Choose architecture or urban-trees. Novel questions require live mode.")
        fixture = read_json(root / "fixtures" / f"{topic}.json")
        run = make_run(root, ResearchBrief(question=fixture["question"]), "demo", Settings(), input, topic)
        typer.echo("SCRIPTED FIXTURE: synthetic sources; no fresh research or live model evaluation.")
        with run_lock(run):
            runtime = Runtime(root, run)
            runtime.execute(auto_approve=auto_approve)
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def run(
    question: Annotated[str, typer.Argument(help="The research question")],
    mode: Annotated[str, typer.Option(help="Explicitly select live; use demo for no-key fixtures")],
    audience: str = "A curious reader",
    input: Annotated[list[Path] | None, typer.Option("--input")] = None,
    model: str | None = None,
    provider: str | None = None,
    max_search_calls: Annotated[int, typer.Option(min=1, max=100)] = 5,
    max_model_calls: Annotated[int, typer.Option(min=1, max=200)] = 16,
    max_sources: Annotated[int, typer.Option(min=1, max=50)] = 8,
    target_sources: Annotated[int, typer.Option(min=1, max=50)] = 3,
    max_fetch_calls: Annotated[int, typer.Option(min=1, max=200)] = 8,
    candidate_pool: Annotated[int, typer.Option(min=1, max=200)] = 10,
    max_output_tokens: Annotated[int, typer.Option(
        min=256, max=8000, help="Output tokens per model reply, sized for three research questions")] = 4000,
    output_token_ceiling: Annotated[int, typer.Option(
        min=256, max=16000, help="Most output tokens an Evidence or Draft reply may grow to")] = 8000,
    min_source_prose: Annotated[int, typer.Option(
        min=0, max=20000, help="Characters of full sentences a web source needs to count; 0 counts any text")] = 1200,
    auto_approve: bool = False,
) -> None:
    """Research a new question using explicitly selected live APIs (credits may be required)."""
    try:
        if mode != "live":
            raise PipelineError("Use --mode live for a new question; use demo for offline fixtures.")
        settings = Settings(
            model=model or os.environ.get("HF_MODEL_ID", "Qwen/Qwen3-32B"),
            provider=provider or os.environ.get("HF_PROVIDER", "cerebras"),
        )
        settings.limits.model_requests = max_model_calls
        settings.limits.search_requests = max_search_calls
        settings.limits.sources = max_sources
        settings.limits.target_sources = target_sources
        settings.limits.fetch_requests = max_fetch_calls
        settings.limits.candidate_pool = candidate_pool
        settings.limits.max_output_tokens = max_output_tokens
        settings.limits.output_token_ceiling = output_token_ceiling
        settings.limits.min_source_prose = min_source_prose
        root = workspace()
        target = make_run(root, ResearchBrief(question=question, audience=audience), mode, settings, input)
        typer.echo(f"Created live run: {target.name}")
        with run_lock(target):
            runtime = Runtime(root, target)
            runtime.execute(auto_approve=auto_approve)
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def status(run_id: str) -> None:
    """Read progress and integration status without requiring API credentials."""
    try:
        root = workspace()
        target = locate(root, run_id)
        manifest = read_record(target / "manifest.json", RunManifest)
        typer.echo(manifest.model_dump_json(indent=2))
        typer.echo(f"Artifacts: {target}")
    except Exception as exc:
        fail(exc)


@app.command()
def review(run_id: str, approve: bool = False, auto_approve: bool = False, retry: bool = False,
           find_more: bool = False, accept_limited: str | None = None) -> None:
    """Approve edited stage files, or retry a failed generation with --retry."""
    try:
        root = workspace()
        target = locate(root, run_id)
        if (find_more or accept_limited is not None) and not approve:
            raise PipelineError("Coverage choices require --approve at Read review.")
        if find_more and accept_limited is not None:
            raise PipelineError("Choose either --find-more or --accept-limited, not both.")
        with run_lock(target):
            runtime = Runtime(root, target)
            if runtime.manifest.status == "complete":
                show(runtime)
                return
            if not approve and not retry:
                show(runtime)
                return
            if retry:
                if runtime.manifest.status != "failed":
                    raise PipelineError("--retry is for failed generations; approve a pending review instead.")
                runtime.execute(retry=True, auto_approve=auto_approve)
            else:
                if runtime.manifest.status != "awaiting_review":
                    raise PipelineError("This run has failed; use --retry or rerun the affected stage.")
                stage = runtime.manifest.pending_stage or ""
                runtime.check_upstream(stage)
                runtime.validate(stage)
                if find_more or accept_limited is not None:
                    if is_legacy(target):
                        raise PipelineError("Use upgrade to create a guarded copy before making coverage decisions.")
                    runtime.review_coverage("find_more" if find_more else "continue_limited",
                                            accept_limited or "")
                runtime.execute(resume=True, auto_approve=auto_approve)
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def rerun(
    run_id: str,
    from_stage: Annotated[str, typer.Option("--from", help="Stage number or name")],
    auto_approve: bool = False,
    max_model_calls: Annotated[int | None, typer.Option(min=1, max=200)] = None,
    max_search_calls: Annotated[int | None, typer.Option(min=1, max=100)] = None,
    max_fetch_calls: Annotated[int | None, typer.Option(min=1, max=200)] = None,
    target_sources: Annotated[int | None, typer.Option(min=1, max=50)] = None,
    max_sources: Annotated[int | None, typer.Option(min=1, max=50)] = None,
    candidate_pool: Annotated[int | None, typer.Option(min=1, max=200)] = None,
    max_output_tokens: Annotated[int | None, typer.Option(min=256, max=8000)] = None,
    output_token_ceiling: Annotated[int | None, typer.Option(min=256, max=16000)] = None,
) -> None:
    """Preserve history and regenerate a stage and its dependents using current instructions."""
    try:
        root = workspace()
        target = locate(root, run_id)
        with run_lock(target):
            runtime = rerun_stage(root, target, stage_name(from_stage), auto_approve,
                                  max_model_calls, max_search_calls, max_fetch_calls=max_fetch_calls,
                                  target_sources=target_sources, max_sources=max_sources,
                                  candidate_pool=candidate_pool, max_output_tokens=max_output_tokens,
                                  output_token_ceiling=output_token_ceiling)
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def upgrade(run_id: str, input: Path | None = None,
            target_sources: Annotated[int, typer.Option(min=1, max=50)] = 3,
            max_fetch_calls: Annotated[int, typer.Option(min=1, max=200)] = 8,
            max_sources: Annotated[int, typer.Option(min=1, max=50)] = 8) -> None:
    """Create a guarded copy with inherited Scope; optionally add a PDF/Markdown document."""
    try:
        root = workspace()
        source = locate(root, run_id)
        settings = read_record(source / "manifest.json", RunManifest).settings
        settings.limits.target_sources = target_sources
        settings.limits.sources = max_sources
        settings.limits.fetch_requests = max_fetch_calls
        settings.limits.candidate_pool = max(10, target_sources)
        settings.limits.search_requests = max(5, settings.limits.search_requests)
        settings.limits.max_output_tokens = max(4000, settings.limits.max_output_tokens)
        settings.limits.output_token_ceiling = max(settings.limits.output_token_ceiling,
                                                   settings.limits.max_output_tokens)
        document = None
        if input is not None:
            path = input.expanduser().resolve()
            if not path.is_file() or path.stat().st_size > settings.limits.download_bytes:
                raise PipelineError("Choose an existing PDF or Markdown document within the size limit.")
            document = path.name, path.read_bytes()
        with run_lock(source):
            target = derive_run(root, source, settings, document)
        with run_lock(target):
            runtime = Runtime(root, target)
            runtime.execute()
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def replay(run_id: str) -> None:
    """Re-execute a completed run using only saved responses, instructions, and reviews."""
    try:
        root = workspace()
        target = locate(root, run_id)
        with run_lock(target):
            runtime = replay_run(root, target)
        show(runtime)
    except Exception as exc:
        fail(exc)


@app.command()
def doctor() -> None:
    """Check local setup; this command never sends API requests."""
    try:
        root = workspace()
        typer.echo(f"Workspace: {root}")
        for name in ("HF_TOKEN", "SERPAPI_API_KEY"):
            typer.echo(f"{name}: {'set' if os.environ.get(name) else 'not set'}")
        typer.echo("Live availability: unverified. A live scope response checks model/schema compatibility.")
        typer.echo("Run uv run research demo to verify the offline environment.")
    except Exception as exc:
        fail(exc)


if __name__ == "__main__":
    app()
