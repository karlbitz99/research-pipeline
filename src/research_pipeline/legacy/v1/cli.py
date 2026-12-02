"""Small terminal commands that expose, rather than hide, the workflow."""

import os
from pathlib import Path
from typing import Annotated

import typer

from .engine import Runtime, make_run, run_lock, stage_name
from .engine import replay as replay_run
from .engine import rerun as rerun_stage
from .models import ResearchBrief, RunManifest, Settings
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
    if manifest.status == "complete":
        typer.echo(f"Report: {runtime.run / 'report.md'}")
    else:
        typer.echo(f"Next: uv run --no-editable research review {manifest.run_id} --approve")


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
def review(run_id: str, approve: bool = False, auto_approve: bool = False, retry: bool = False) -> None:
    """Approve edited stage files, or retry a failed generation with --retry."""
    try:
        root = workspace()
        target = locate(root, run_id)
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
) -> None:
    """Preserve history and regenerate a stage and its dependents using current instructions."""
    try:
        root = workspace()
        target = locate(root, run_id)
        with run_lock(target):
            runtime = rerun_stage(root, target, stage_name(from_stage), auto_approve,
                                  max_model_calls, max_search_calls)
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
