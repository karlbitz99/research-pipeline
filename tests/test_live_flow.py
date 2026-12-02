import pytest

from research_pipeline.adapters import FixtureClient, LiveClient
from research_pipeline.engine import Runtime, make_run
from research_pipeline.models import ResearchBrief, Settings
from research_pipeline.storage import PipelineError, read_json, write_json


def test_live_graph_with_mocked_service_boundaries(workspace, monkeypatch):
    """Exercises live-mode accounting and wiring, without claiming a live service test."""
    monkeypatch.setenv("HF_TOKEN", "hf_DUMMY")
    monkeypatch.setenv("SERPAPI_API_KEY", "DUMMY")
    payload = read_json(workspace / "fixtures/architecture.json")
    for index, source in enumerate(payload["sources"]):
        source["url"] = source["url"].replace("example.org", f"source{index}.example.org")
    write_json(workspace / "fixtures/architecture.json", payload)
    fixture = FixtureClient(workspace / "fixtures/architecture.json")
    monkeypatch.setattr(LiveClient, "model", lambda self, request: fixture.model(request))
    monkeypatch.setattr(LiveClient, "search", lambda self, request: fixture.search(request))
    monkeypatch.setattr(LiveClient, "fetch", lambda self, request: fixture.fetch(request))
    settings = Settings()
    settings.limits.target_sources = 2
    settings.limits.min_source_prose = 0  # Fixture sources are a few lines long.
    path = make_run(workspace, ResearchBrief(question=fixture.fixture["question"]), "live", settings)
    runtime = Runtime(workspace, path)
    runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert runtime.manifest.usage.external_requests == 8
    assert "verified" in runtime.manifest.live_integrations["hugging_face"]
    assert "verified" in runtime.manifest.live_integrations["serpapi"]
    assert "hf_DUMMY" not in "".join(path.read_text() for path in (
        runtime.run / "recordings"
    ).glob("*.json"))


def test_incompatible_live_model_stops_before_search(workspace, monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_DUMMY")
    monkeypatch.setenv("SERPAPI_API_KEY", "DUMMY")

    def incompatible(*args):
        raise PipelineError("Model/provider does not support this schema")

    monkeypatch.setattr(LiveClient, "model", incompatible)
    path = make_run(workspace, ResearchBrief(question="A question"), "live", Settings())
    runtime = Runtime(workspace, path)
    with pytest.raises(PipelineError, match="does not support"):
        runtime.execute(auto_approve=True)
    assert runtime.manifest.usage.search_requests == 0
    assert runtime.manifest.status == "failed"


def test_audit_flags_cannot_bypass_mechanical_checks(new_run):
    runtime = new_run()
    runtime.execute()
    for _ in range(4):
        runtime.execute(resume=True)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "06_verify"
    path = runtime.run / "05_draft/draft.md"
    path.write_text(path.read_text().replace("[E1]", "[E999]"))
    path = runtime.run / "06_verify/audit.json"
    audit = read_json(path)
    assert not audit["mechanical_issues"]
    audit["mechanical_issues"] = []
    write_json(path, audit)
    with pytest.raises(PipelineError, match="unknown evidence"):
        runtime.validate("06_verify")


def test_retry_failed_stage_continues_without_repeating_scope(new_run, workspace):
    runtime = new_run()
    fixture = runtime.recorder.client
    calls = 0

    def fail_once(request):
        nonlocal calls
        calls += 1
        if request["stage"] == "04_evidence":
            raise PipelineError("Temporary account issue requiring manual intervention")
        return fixture.model(request)

    runtime.recorder.client = type("Client", (), {
        "model": staticmethod(fail_once), "search": fixture.search, "fetch": fixture.fetch,
    })()
    with pytest.raises(PipelineError, match="manual intervention"):
        runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "failed"
    scope_calls = calls
    resumed = Runtime(workspace, runtime.run)
    resumed.execute(retry=True, auto_approve=True)
    assert resumed.manifest.status == "complete"
    assert calls == scope_calls
    assert resumed.manifest.usage.model_requests == 5
