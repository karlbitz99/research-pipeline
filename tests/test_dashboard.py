"""Dashboard acceptance tests exercise the real graph without external services."""

import argparse
import base64
import contextlib
import http.client
import importlib.util
import json
import os
import re
import threading
import time
from pathlib import Path

import pytest

from research_pipeline.adapters import LiveClient
from research_pipeline.storage import PipelineError, write_json

spec = importlib.util.spec_from_file_location(
    "dashboard_server", Path(__file__).resolve().parents[1] / "dashboard/server.py"
)
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


@pytest.fixture
def dashboard(workspace, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Dashboard tests must never construct a live API client")

    monkeypatch.setattr("research_pipeline.engine.LiveClient", forbidden)
    app = server.Dashboard(workspace)
    yield app
    app.close()


def wait_job(app, job):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        result = app.get_job(job["id"])
        if result["status"] not in {"queued", "running"}:
            return result
        time.sleep(0.01)
    pytest.fail("Local graph did not reach a checkpoint within 15 seconds")


def start(app, *, guided=True, fixture="architecture", **kwargs):
    result = app.start(server.NewRun(
        mode="demo", fixture=fixture, guided=guided,
        request_id=f"request-{time.monotonic_ns()}", **kwargs,
    ))
    assert wait_job(app, result["job"])["status"] == "finished"
    return result["run_id"]


def action(app, run_id, name, stage=None):
    result = app.act(run_id, server.Action(action=name, stage=stage,
                                         expected_review=app.detail(run_id)["review_token"]))
    return wait_job(app, result["job"])


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_dashboard_automatic_demo_runs_real_graph(dashboard, topic):
    run_id = start(dashboard, guided=False, fixture=topic)
    data = dashboard.detail(run_id)
    assert data["manifest"]["status"] == "complete"
    assert all(stage["status"] == "complete" for stage in data["stages"])
    assert data["manifest"]["usage"]["external_requests"] == 0
    assert data["manifest"]["report_format"] == "structured-v1"
    assert data["report_available"]
    assert "SCRIPTED OFFLINE FIXTURE" in dashboard.artifact(run_id, "report.md")["content"]
    report = dashboard.artifact(run_id, "report.md")
    assert all(report["traceability"]["structure"].values())
    assert report["traceability"]["issues"] == []
    assert "revision" not in report and "presentation" not in report
    assert dashboard.artifact(run_id, "traceability.json")["content"]


@pytest.mark.parametrize("presentation", ["matching", "stale", "changed_words", "malformed"])
def test_report_reading_copy_preserves_original_and_requires_matching_content(dashboard, presentation):
    run_id = start(dashboard, guided=False)
    run = dashboard.locate(run_id)
    original = dashboard.artifact(run_id, "report.md")
    report_before = (run / "report.md").read_bytes()
    manifest_before = (run / "manifest.json").read_bytes()
    path = run / "factory/report-presentation.json"
    if presentation == "malformed":
        path.write_text('{')
    else:
        write_json(path, {
            "source_sha256": "0" * 64 if presentation == "stale" else original["sha256"],
            "markdown": original["content"].replace("\n\n", "\n\n\n") + ("Added unsupported claim" if presentation == "changed_words" else ""),
        })
    result = dashboard.artifact(run_id, "report.md")
    assert result["content"] == original["content"]
    assert ("presentation" in result) == (presentation == "matching")
    if presentation == "matching":
        assert result["presentation"]["content"] != original["content"]
    assert (run / "report.md").read_bytes() == report_before
    assert (run / "manifest.json").read_bytes() == manifest_before


def test_report_traceability_maps_every_citation_to_reviewed_source_text(dashboard):
    run_id = start(dashboard, guided=False)
    trace = dashboard.artifact(run_id, "report.md")["traceability"]
    assert len(trace["items"]) == 6 and len(trace["sources"]) == 2
    assert trace["issues"] == []
    for item in trace["items"]:
        assert item["valid"]
        assert item["excerpt"] in item["segment_text"]
        assert item["source"]["id"] == item["source_id"]
        assert item["segment_id"] in item["location"]
        assert item["source_path"] == f"03_read/texts/{item['source_id']}.md"
    assert {id_ for source in trace["sources"] for id_ in source["evidence_ids"]} == {item["id"] for item in trace["items"]}


@pytest.mark.parametrize("damage", ["bad_excerpt", "changed_source", "unknown_evidence"])
def test_report_traceability_exposes_broken_provenance(dashboard, damage):
    run_id = start(dashboard, guided=False)
    run = dashboard.locate(run_id)
    evidence = json.loads((run / "04_evidence/evidence.json").read_text())
    if damage == "bad_excerpt":
        evidence["items"][0]["excerpt"] = "Invented excerpt not present in the source"
        write_json(run / "04_evidence/evidence.json", evidence)
    elif damage == "changed_source":
        path = run / f"03_read/texts/{evidence['items'][0]['source_id']}.md"
        path.write_text(path.read_text() + "\nAn unreviewed source edit.")
    else:
        with (run / "report.md").open("a") as stream:
            stream.write("\nUnknown claim [E99]\n")
    trace = dashboard.artifact(run_id, "report.md")["traceability"]
    assert trace["issues"]
    assert any(not item["valid"] for item in trace["items"])


@pytest.mark.parametrize("state", ["matching", "stale_input", "unknown_citation", "missing_conclusion", "changed_source"])
def test_editorial_revision_requires_bound_sources_structure_and_valid_citations(dashboard, state):
    run_id = start(dashboard, guided=False)
    run = dashboard.locate(run_id)
    original = (run / "report.md").read_bytes()
    content = "# Reviewed fixture\n\n## Main claim\n\nA qualified synthesis. [E1]\n\n## Supporting analysis\n\nAn attributed teaching finding. [E1]\n\n## Conclusion\n\nA limited answer. [E1]\n\n## References\n\nSee source and evidence records.\n"
    if state == "unknown_citation":
        content += "\nUnsupported citation [E99]\n"
    if state == "missing_conclusion":
        content = content.replace("## Conclusion", "## Other notes")
    (run / "report.reviewed.md").write_text(content)
    from research_pipeline.storage import digest
    docs = json.loads((run / "03_read/documents.json").read_text())
    inputs = [*server.REVISION_INPUTS, *(f"03_read/texts/{doc['source']['id']}.md" for doc in docs["documents"])]
    hashes = {path: digest((run / path).read_bytes()) for path in inputs}
    if state == "stale_input":
        hashes["04_evidence/evidence.json"] = "0" * 64
    write_json(run / "factory/report-revision.json", {
        "input_hashes": hashes, "revision_sha256": digest(content),
    })
    if state == "changed_source":
        path = run / f"03_read/texts/{docs['documents'][0]['source']['id']}.md"
        path.write_text(path.read_text() + "\nAn unreviewed change.")
    artifact = dashboard.artifact(run_id, "report.md")
    assert ("revision" in artifact) == (state == "matching")
    assert (run / "report.md").read_bytes() == original
    if state == "matching":
        assert all(artifact["revision"]["traceability"]["structure"].values())
        assert artifact["revision"]["traceability"]["issues"] == []


def test_guided_edit_is_validated_and_consumed_after_resume(dashboard):
    run_id = start(dashboard)
    data = dashboard.detail(run_id)
    assert data["manifest"]["pending_stage"] == "01_scope"
    assert data["manifest"]["usage"]["search_requests"] == 0
    original = dashboard.artifact(run_id, "01_scope/plan.json")
    plan = json.loads(original["content"])
    plan["question"] = "My reviewed research question"
    dashboard.edit(run_id, server.EditArtifact(
        path=original["path"], content=json.dumps(plan), expected_sha256=original["sha256"],
    ))
    assert dashboard.detail(run_id)["stages"][0]["edited"]
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    assert "My reviewed research question" in dashboard.artifact(run_id, "report.md")["content"]
    assert dashboard.manifest(run_id).usage.model_requests == 4


def test_invalid_or_stale_edit_does_not_replace_handoff(dashboard):
    run_id = start(dashboard)
    original = dashboard.artifact(run_id, "01_scope/plan.json")
    with pytest.raises(PipelineError):
        dashboard.edit(run_id, server.EditArtifact(
            path=original["path"], content="{}", expected_sha256=original["sha256"],
        ))
    assert dashboard.artifact(run_id, original["path"])["content"] == original["content"]
    with pytest.raises(server.RequestError, match="changed"):
        dashboard.edit(run_id, server.EditArtifact(
            path=original["path"], content=original["content"], expected_sha256="0" * 64,
        ))
    action(dashboard, run_id, "approve")
    with pytest.raises(server.RequestError, match="current review"):
        dashboard.edit(run_id, server.EditArtifact(
            path=original["path"], content=original["content"], expected_sha256=original["sha256"],
        ))


def test_evidence_excerpt_edit_is_rejected_and_restored(dashboard):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    original = dashboard.artifact(run_id, "04_evidence/evidence.json")
    evidence = json.loads(original["content"])
    evidence["items"][0]["excerpt"] = "An invented quotation with no supporting passage"
    with pytest.raises(PipelineError):
        dashboard.edit(run_id, server.EditArtifact(
            path=original["path"], content=json.dumps(evidence), expected_sha256=original["sha256"],
        ))
    assert dashboard.artifact(run_id, original["path"])["content"] == original["content"]


@pytest.mark.parametrize("field,value,expected", [
    ("excerpt", "A quote invented by a model", "excerpt does not match"),
    ("segment_id", "p999-b999", "missing segment"),
    ("source_id", "S000000000000", "missing source"),
])
def test_evidence_diagnostics_show_saved_source_and_block_approval(dashboard, field, value, expected):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    run = dashboard.locate(run_id)
    evidence = json.loads((run / "04_evidence/evidence.json").read_text())
    evidence["items"][0][field] = value
    write_json(run / "04_evidence/evidence.json", evidence)
    before = dashboard.manifest(run_id).usage.model_dump()
    jobs = len(dashboard.jobs)
    data = dashboard.detail(run_id)
    check = data["evidence_validation"]
    assert check["valid"] == check["total"] - 1
    assert expected in check["items"][0]["issues"][0]
    assert bool(check["items"][0]["segment_text"]) == (field == "excerpt")
    with pytest.raises(PipelineError, match=expected):
        dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"]))
    assert len(dashboard.jobs) == jobs  # Preflight fails before scheduling any execution.
    assert dashboard.manifest(run_id).status == "awaiting_review"
    assert dashboard.manifest(run_id).usage.model_dump() == before
    assert "04_evidence/evidence.json" in dashboard.detail(run_id)["editable"]


def test_failed_evidence_review_reopens_without_generation_and_replays_edits(dashboard):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    run = dashboard.locate(run_id)
    original = (run / "04_evidence/evidence.json").read_text()
    evidence = json.loads(original)
    evidence["items"][0]["excerpt"] = "An invented quote"
    write_json(run / "04_evidence/evidence.json", evidence)
    # Reproduce an older dashboard/CLI approval failure in the actual review node.
    runtime = server.Runtime(dashboard.root, run)
    with pytest.raises(PipelineError, match="excerpt does not match"):
        runtime.execute(resume=True)
    before = dashboard.manifest(run_id).usage.model_dump()
    data = dashboard.detail(run_id)
    assert data["can_reopen_evidence"]
    with pytest.raises(server.RequestError, match="gate changed"):
        dashboard.act(run_id, server.Action(action="reopen_evidence", expected_review="0" * 64))
    assert action(dashboard, run_id, "reopen_evidence")["status"] == "finished"
    assert dashboard.manifest(run_id).status == "awaiting_review"
    assert dashboard.manifest(run_id).usage.model_dump() == before
    assert len(list((run / "factory/review-recovery").glob("*/incident.json"))) == 1
    assert json.loads(next((run / "factory/review-recovery").glob("*/evidence.json")).read_text()) == evidence
    artifact = dashboard.artifact(run_id, "04_evidence/evidence.json")
    corrected = json.loads(original)
    corrected["items"][0]["claim"] = "A reviewed, narrower teaching claim"
    dashboard.edit(run_id, server.EditArtifact(path=artifact["path"],
                   content=json.dumps(corrected), expected_sha256=artifact["sha256"]))
    assert dashboard.detail(run_id)["evidence_validation"]["issues"] == []
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    assert dashboard.manifest(run_id).pending_stage == "05_draft"
    assert dashboard.manifest(run_id).usage.model_requests == before["model_requests"] + 1
    assert dashboard.manifest(run_id).reviews[-1].before_hashes != dashboard.manifest(run_id).reviews[-1].after_hashes
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    result = action(dashboard, run_id, "replay")
    assert result["status"] == "finished", result
    assert dashboard.artifact(result["target_run_id"], "report.md")["content"] == dashboard.artifact(run_id, "report.md")["content"]
    assert dashboard.manifest(result["target_run_id"]).usage.external_requests == 0


@pytest.mark.parametrize("version", ["v2", "v3", "v4", "v5", "v6"])
def test_reopening_evidence_keeps_an_older_run_loadable(dashboard, version):
    import importlib

    from research_pipeline.compat import legacy_module
    models = importlib.import_module(f"research_pipeline.legacy.{version}.models")
    question = json.loads((dashboard.root / "fixtures/architecture.json").read_text())["question"]
    run = legacy_module(version).make_run(
        dashboard.root, models.ResearchBrief(question=question), "demo", models.Settings(),
        fixture="architecture")
    server.Runtime(dashboard.root, run).execute()
    for _ in range(3):
        assert action(dashboard, run.name, "approve")["status"] == "finished"
    original = (run / "04_evidence/evidence.json").read_text()
    evidence = json.loads(original)
    evidence["items"][0]["excerpt"] = "An invented quote"
    write_json(run / "04_evidence/evidence.json", evidence)
    with pytest.raises(PipelineError, match="excerpt does not match"):
        server.Runtime(dashboard.root, run).execute(resume=True)
    keys = set(json.loads((run / "manifest.json").read_text()))
    assert action(dashboard, run.name, "reopen_evidence")["status"] == "finished"
    assert set(json.loads((run / "manifest.json").read_text())) == keys
    (run / "04_evidence/evidence.json").write_text(original)
    while dashboard.manifest(run.name).status != "complete":
        assert action(dashboard, run.name, "approve")["status"] == "finished"


def test_failed_evidence_generation_cannot_reopen_as_a_review(dashboard, monkeypatch):
    run_id = start(dashboard)
    for _ in range(2):
        action(dashboard, run_id, "approve")
    def unavailable(*args):
        raise PipelineError("Provider unavailable before Evidence was generated")
    monkeypatch.setattr(server.Runtime, "evidence", unavailable)
    assert action(dashboard, run_id, "approve")["status"] == "failed"
    assert not dashboard.detail(run_id)["can_reopen_evidence"]
    assert action(dashboard, run_id, "reopen_evidence")["status"] == "failed"
    assert dashboard.manifest(run_id).status == "failed"


def followup_with_reviewed_evidence(app, run_id=None):
    """Reach a real second Evidence pass after an explicit first-pass edit."""
    run_id = run_id or start(app)
    for _ in range(3):
        action(app, run_id, "approve")
    artifact = app.artifact(run_id, "04_evidence/evidence.json")
    approved = json.loads(artifact["content"])
    approved["items"][0]["claim"] = "A narrower teaching claim retained by explicit review"
    approved["followup_queries"] = ["one targeted fixture follow-up"]
    app.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(approved),
                                        expected_sha256=artifact["sha256"]))
    assert app.detail(run_id)["can_follow_up"]
    result = app.act(run_id, server.Action(action="approve", follow_up=True,
                                         expected_review=app.detail(run_id)["review_token"]))
    assert wait_job(app, result["job"])["status"] == "finished"
    assert app.manifest(run_id).pending_stage == "02_discover"
    assert action(app, run_id, "approve")["status"] == "finished"
    data = app.detail(run_id)
    result = app.act(run_id, server.Action(action="approve", expected_review=data["review_token"],
        coverage_decision="continue_limited", coverage_reason="Fixture has no additional sources.",
        expected_coverage=data["summary"]["coverage"]["assessment_signature"]))
    assert wait_job(app, result["job"])["status"] == "finished"
    assert app.manifest(run_id).semantic_round == 1
    assert app.manifest(run_id).pending_stage == "04_evidence"
    return run_id, approved


def suggest_follow_up(app, run_id):
    """Save suggested searches as if Evidence had generated them."""
    run = app.locate(run_id)
    path = run / "04_evidence/evidence.json"
    evidence = json.loads(path.read_text())
    evidence["followup_queries"] = ["one suggested search"]
    write_json(path, evidence)
    manifest = app.manifest(run_id)
    manifest.initial_hashes["04_evidence/evidence.json"] = server.digest(path.read_bytes())
    write_json(run / "manifest.json", manifest)


def test_approving_evidence_goes_to_draft_and_keeps_suggestions_as_gaps(dashboard):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    suggest_follow_up(dashboard, run_id)
    assert dashboard.detail(run_id)["can_follow_up"]
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    manifest = dashboard.manifest(run_id)
    assert (manifest.pending_stage, manifest.semantic_round, manifest.round) == ("05_draft", 0, 0)
    evidence = json.loads(dashboard.artifact(run_id, "04_evidence/evidence.json")["content"])
    assert evidence["followup_queries"] == []
    assert evidence["gaps"][-1] == "Unperformed follow-up suggestion: one suggested search"
    data = dashboard.detail(run_id)
    review = manifest.reviews[-1]
    name = "04_evidence/evidence.json"
    assert data["follow_up_skips"] == {review.after_hashes[name]: review.before_hashes[name]}
    assert not data["stages"][3]["edited"]  # Skipping is not a reviewer's edit.
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    replayed = action(dashboard, run_id, "replay")
    assert replayed["status"] == "finished", replayed
    assert dashboard.artifact(replayed["target_run_id"], "report.md")["content"] == dashboard.artifact(run_id, "report.md")["content"]


def test_skipping_a_follow_up_does_not_hide_a_real_evidence_edit(dashboard):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    artifact = dashboard.artifact(run_id, "04_evidence/evidence.json")
    evidence = json.loads(artifact["content"])
    evidence["items"][0]["claim"] = "A claim the reviewer narrowed"
    evidence["followup_queries"] = ["one suggested search"]
    dashboard.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(evidence),
                                             expected_sha256=artifact["sha256"]))
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    assert dashboard.manifest(run_id).pending_stage == "05_draft"
    assert dashboard.detail(run_id)["stages"][3]["edited"]


def test_follow_up_is_refused_when_nothing_is_suggested(dashboard):
    run_id = start(dashboard)
    for pending in ("01_scope", "04_evidence"):
        while dashboard.manifest(run_id).pending_stage != pending:
            action(dashboard, run_id, "approve")
        with pytest.raises(server.RequestError, match="not available"):
            dashboard.act(run_id, server.Action(action="approve", follow_up=True,
                                              expected_review=dashboard.detail(run_id)["review_token"]))
        assert dashboard.manifest(run_id).status == "awaiting_review"


def test_restore_approved_records_after_followup_preserves_history_and_replay(dashboard):
    run_id, approved = followup_with_reviewed_evidence(dashboard)
    run = dashboard.locate(run_id)
    candidate_path = run / "04_evidence/evidence.json"
    candidate = json.loads(candidate_path.read_text())
    candidate["items"][0]["excerpt"] += " [invalid follow-up quotation]"
    write_json(candidate_path, candidate)
    data = dashboard.detail(run_id)
    prior = data["reviewed_evidence"]
    assert prior["can_restore"] and prior["count"] == len(approved["items"])
    assert prior["retained"] == len(approved["items"]) - 1
    before = dashboard.manifest(run_id).usage.model_dump()
    result = dashboard.act(run_id, server.Action(action="restore_evidence",
        expected_review=data["review_token"], expected_evidence=prior["current_sha256"]))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    restored = json.loads(candidate_path.read_text())
    assert restored["items"] == approved["items"]
    assert dashboard.manifest(run_id).status == "awaiting_review"
    assert dashboard.manifest(run_id).usage.model_dump() == before
    assert dashboard.detail(run_id)["evidence_validation"]["issues"] == []
    archive = next((run / "factory/evidence-restores").glob("*/candidate-before.json"))
    assert json.loads(archive.read_text()) == candidate
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    replayed = action(dashboard, run_id, "replay")
    assert replayed["status"] == "finished", replayed
    assert dashboard.artifact(replayed["target_run_id"], "report.md")["content"] == dashboard.artifact(run_id, "report.md")["content"]
    assert dashboard.manifest(replayed["target_run_id"]).usage.external_requests == 0


def test_a_run_from_before_evidence_titles_still_renders_and_restores(dashboard):
    import importlib

    from research_pipeline.compat import legacy_module
    models = importlib.import_module("research_pipeline.legacy.v8.models")
    question = json.loads((dashboard.root / "fixtures/architecture.json").read_text())["question"]
    run = legacy_module("v8").make_run(dashboard.root, models.ResearchBrief(question=question),
                                       "demo", models.Settings(), fixture="architecture")
    server.Runtime(dashboard.root, run).execute()
    run_id, approved = followup_with_reviewed_evidence(dashboard, run.name)
    assert dashboard.manifest(run_id).schema_version == 8
    assert approved["items"] and not any("title" in item for item in approved["items"])
    data = dashboard.detail(run_id)
    assert data["evidence_validation"]["issues"] == []
    assert not any("title" in item for item in data["summary"]["evidence"]["items"])
    # Restoring writes back only the fields the records had, or schema 8 would refuse the file.
    path = run / "04_evidence/evidence.json"
    candidate = json.loads(path.read_text())
    candidate["items"][0]["excerpt"] += " [invalid follow-up quotation]"
    write_json(path, candidate)
    data = dashboard.detail(run_id)
    result = dashboard.act(run_id, server.Action(
        action="restore_evidence", expected_review=data["review_token"],
        expected_evidence=data["reviewed_evidence"]["current_sha256"]))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    assert json.loads(path.read_text())["items"] == approved["items"]
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    # The report and its trace show each record by its ID alone.
    report = dashboard.artifact(run_id, "report.md")
    trail = report["content"].split("## Evidence trail", 1)[1]
    headings = [line for line in trail.splitlines() if line.startswith("### ")]
    assert headings and all(re.fullmatch(r"### E[1-9][0-9]*", line) for line in headings)
    trace = report["traceability"]
    assert trace["issues"] == [] and trace["items"]
    assert all(item["title"] == "" for item in trace["items"])


def test_a_reviewers_edited_title_is_saved_and_shown(dashboard):
    run_id = start(dashboard)
    for _ in range(3):
        action(dashboard, run_id, "approve")
    artifact = dashboard.artifact(run_id, "04_evidence/evidence.json")
    evidence = json.loads(artifact["content"])
    assert all(item["title"] for item in evidence["items"])
    evidence["items"][0]["title"] = "A reviewer's plainer title for the first quote"
    artifact = dashboard.edit(run_id, server.EditArtifact(
        path=artifact["path"], content=json.dumps(evidence), expected_sha256=artifact["sha256"]))
    data = dashboard.detail(run_id)
    assert data["summary"]["evidence"]["items"][0]["title"] == evidence["items"][0]["title"]
    view = dashboard.artifact(run_id, "04_evidence/evidence.md")["content"]
    assert "not a quote): A reviewer's plainer title for the first quote" in view
    # A save that drops a title is refused, and the saved handoff is left as it was.
    evidence["items"][1]["title"] = " "
    with pytest.raises(PipelineError, match="E2 needs a title"):
        dashboard.edit(run_id, server.EditArtifact(
            path=artifact["path"], content=json.dumps(evidence), expected_sha256=artifact["sha256"]))
    assert dashboard.artifact(run_id, "04_evidence/evidence.json")["sha256"] == artifact["sha256"]
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    report = dashboard.artifact(run_id, "report.md")
    assert "### E1 — A reviewer's plainer title for the first quote" in report["content"]
    assert report["traceability"]["items"][0]["title"] == evidence["items"][0]["title"]


def test_restore_rejects_changed_candidates_without_mutation(dashboard):
    run_id, _ = followup_with_reviewed_evidence(dashboard)
    data = dashboard.detail(run_id)
    path = dashboard.locate(run_id) / "04_evidence/evidence.json"
    candidate = json.loads(path.read_text())
    candidate["gaps"].append("Another editor changed this handoff")
    write_json(path, candidate)
    before = path.read_bytes()
    result = dashboard.act(run_id, server.Action(action="restore_evidence",
        expected_review=data["review_token"], expected_evidence=data["reviewed_evidence"]["current_sha256"]))
    job = wait_job(dashboard, result["job"])
    assert job["status"] == "failed" and "Candidate Evidence changed" in job["error"]
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["approved_snapshot", "selected_segment"])
def test_restore_requires_intact_snapshot_and_matching_current_sources(dashboard, damage):
    run_id, _ = followup_with_reviewed_evidence(dashboard)
    run = dashboard.locate(run_id)
    prior = dashboard.detail(run_id)["reviewed_evidence"]
    if damage == "approved_snapshot":
        (run / prior["path"]).write_text('{}')
    else:
        docs = json.loads((run / "03_read/documents.json").read_text())
        for doc in docs["documents"]:
            for segment in doc["segments"]:
                segment["text"] = "Selected text changed after its approval."
        write_json(run / "03_read/documents.json", docs)
    before = (run / "04_evidence/evidence.json").read_bytes()
    data = dashboard.detail(run_id)
    assert not data["reviewed_evidence"]["can_restore"]
    assert data["reviewed_evidence"]["issues"]
    result = dashboard.act(run_id, server.Action(action="restore_evidence",
        expected_review=data["review_token"], expected_evidence=prior["current_sha256"]))
    assert wait_job(dashboard, result["job"])["status"] == "failed"
    assert (run / "04_evidence/evidence.json").read_bytes() == before


def test_replay_and_rerun_keep_history(dashboard):
    run_id = start(dashboard, guided=False)
    original = dashboard.artifact(run_id, "report.md")["content"]
    replay = action(dashboard, run_id, "replay")
    assert replay["status"] == "finished", replay
    assert replay["target_run_id"] != run_id
    assert dashboard.artifact(replay["target_run_id"], "report.md")["content"] == original
    assert dashboard.manifest(replay["target_run_id"]).usage.external_requests == 0
    write_json(dashboard.locate(run_id) / "dashboard.json", {"guided": True})
    assert action(dashboard, run_id, "rerun", "05_draft")["status"] == "finished"
    assert dashboard.manifest(run_id).generation == 2
    assert not dashboard.detail(run_id)["report_available"]
    assert (dashboard.locate(run_id) / "history/exports-before-2/report.md").exists()


def test_duplicate_request_is_idempotent(dashboard):
    payload = server.NewRun(mode="demo", request_id="stable-request-id")
    first = dashboard.start(payload)
    second = dashboard.start(payload)
    assert first["run_id"] == second["run_id"]
    wait_job(dashboard, first["job"])
    assert len(dashboard.state()["runs"]) == 1
    with pytest.raises(server.RequestError, match="different content"):
        dashboard.start(payload.model_copy(update={"guided": False}))


def test_stale_browser_cannot_approve_a_different_gate(dashboard):
    run_id = start(dashboard)
    previous = dashboard.detail(run_id)["review_token"]
    action(dashboard, run_id, "approve")
    with pytest.raises(server.RequestError, match="review gate changed"):
        dashboard.act(run_id, server.Action(action="approve", expected_review=previous))
    assert dashboard.manifest(run_id).pending_stage == "02_discover"


def test_missing_keys_prevents_live_run_creation(dashboard, monkeypatch):
    monkeypatch.setattr("research_pipeline.engine.LiveClient", LiveClient)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    with pytest.raises(PipelineError, match="HF_TOKEN"):
        dashboard.start(server.NewRun(question="Any arbitrary research question?", request_id="no-credentials"))
    assert dashboard.state()["runs"] == []


def test_live_question_and_limits_are_forwarded_without_fixture(dashboard, monkeypatch):
    captured = {}
    original_make_run = server.make_run

    def make_run(root, brief, mode, settings, fixture):
        captured.update(question=brief.question, mode=mode, settings=settings, fixture=fixture)
        # Build only a local fixture run so this test does not require any live client.
        return original_make_run(root, brief, "demo", settings, fixture="architecture")

    monkeypatch.setattr(server, "make_run", make_run)
    monkeypatch.setattr(dashboard, "execute", lambda run, pause: run.name)
    result = dashboard.start(server.NewRun(question="What shapes coral reef recovery?",
                                         max_model_calls=7, max_sources=4,
                                         request_id="arbitrary-live-question"))
    wait_job(dashboard, result["job"])
    assert captured["question"] == "What shapes coral reef recovery?"
    assert captured["mode"] == "live" and captured["fixture"] is None
    assert captured["settings"].limits.model_requests == 7
    assert captured["settings"].limits.sources == 4
    assert captured["settings"].limits.search_requests == 5
    assert captured["settings"].limits.max_output_tokens == 4000


def test_truncated_model_response_diagnostic_is_separate_from_call_budget(dashboard, monkeypatch):
    from research_pipeline.adapters import FixtureClient

    original_model = FixtureClient.model

    def truncated(client, request):
        if request["stage"] == "04_evidence":
            return {"content": '{"items":[{"id":"E1",', "usage": {
                "completion_tokens": request["max_tokens"],
                "completion_tokens_details": {"reasoning_tokens": 800},
            }}
        return original_model(client, request)

    monkeypatch.setattr(FixtureClient, "model", truncated)
    result = dashboard.start(server.NewRun(mode="demo", guided=False, max_output_tokens=2000,
                                          request_id="truncated-evidence-test"))
    assert wait_job(dashboard, result["job"])["status"] == "failed"
    data = dashboard.detail(result["run_id"])
    assert data["manifest"]["usage"]["model_requests"] == 3
    assert data["diagnostic"]["kind"] == "output_token_limit"
    assert len(data["diagnostic"]["attempts"]) == 2
    assert "3 of 8 model requests" in data["diagnostic"]["message"]
    assert "2,000-token" in data["diagnostic"]["message"]
    # Fix only the mocked boundary, then use the actual rerun implementation.
    monkeypatch.setattr(FixtureClient, "model", original_model)
    rerun = dashboard.act(result["run_id"], server.Action(
        action="rerun", stage="04_evidence", max_output_tokens=4000,
    ))
    assert wait_job(dashboard, rerun["job"])["status"] == "finished"
    data = dashboard.detail(result["run_id"])
    assert data["manifest"]["status"] == "complete"
    assert data["diagnostic"] is None
    assert data["manifest"]["usage"]["search_requests"] == 2
    assert data["manifest"]["usage"]["fetch_requests"] == 2
    assert data["manifest"]["usage"]["external_requests"] == 0
    assert dashboard.artifact(result["run_id"], "report.md")["content"]
    assert action(dashboard, result["run_id"], "replay")["status"] == "finished"


def add_subquestions(app, run_id, count):
    """Edit the Scope handoff at its review, as a reviewer would."""
    artifact = app.artifact(run_id, "01_scope/plan.json")
    plan = json.loads(artifact["content"])
    plan["subquestions"] += [f"An added subquestion {n + 1}?" for n in range(count)]
    app.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(plan),
                                         expected_sha256=artifact["sha256"]))


def sent_budgets(app, run_id, stage):
    run = app.locate(run_id)
    return sorted({record["request"]["max_tokens"] for record in (
        json.loads(path.read_text()) for path in (run / "recordings").glob("*.json"))
        if record["kind"] == "model" and record["request"]["stage"] == stage})


def test_scoreboard_and_run_details_show_each_stages_reply_budget(dashboard):
    run_id = start(dashboard)
    budget = dashboard.detail(run_id)["output_budget"]
    assert budget["scaled"] and budget["questions"] == 3 and budget["ceiling"] == 8000
    assert set(budget["stages"].values()) == {4000}
    assert budget["summary"] == ("4,000 output tokens per model reply. 3 research questions; "
                                 "Evidence and Draft would get more beyond 3, up to 8,000.")
    add_subquestions(dashboard, run_id, 2)
    budget = dashboard.detail(run_id)["output_budget"]
    assert budget["questions"] == 5 and budget["scaled_stages"] == ["04_evidence", "05_draft"]
    assert budget["stages"] == {"01_scope": 4000, "02_discover": 4000, "03_read": 4000,
                                "04_evidence": 6667, "05_draft": 6667, "06_verify": 4000}
    assert budget["summary"] == ("4,000 output tokens per model reply; Evidence and Draft get 6,667 "
                                 "for 5 research questions (4,000 covers 3, ceiling 8,000).")
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    # What the dashboard shows is what each stage sent.
    for stage in ("01_scope", "04_evidence", "05_draft", "06_verify"):
        assert sent_budgets(dashboard, run_id, stage) == [budget["stages"][stage]]
    with pytest.raises(ValueError, match="ceiling cannot be lower"):
        server.NewRun(mode="demo", max_output_tokens=6000, output_token_ceiling=4000,
                      request_id="ceiling-below-budget")


def test_a_saved_runtime_shows_one_reply_budget(dashboard):
    import importlib

    from research_pipeline.compat import legacy_module
    models = importlib.import_module("research_pipeline.legacy.v6.models")
    question = json.loads((dashboard.root / "fixtures/architecture.json").read_text())["question"]
    run = legacy_module("v6").make_run(dashboard.root, models.ResearchBrief(question=question), "demo",
                                       models.Settings(), fixture="architecture")
    server.Runtime(dashboard.root, run).execute()
    add_subquestions(dashboard, run.name, 2)
    budget = dashboard.detail(run.name)["output_budget"]
    assert not budget["scaled"] and budget["scaled_stages"] == []
    assert set(budget["stages"].values()) == {2000} and budget["ceiling"] == 2000
    assert budget["summary"] == "2,000 output tokens per model reply at every stage (saved runtime)."


def test_complete_replies_rejected_by_checks_are_not_called_a_token_limit(dashboard, monkeypatch):
    from research_pipeline.adapters import FixtureClient

    original_model = FixtureClient.model

    def inline_citations(client, request):
        result = original_model(client, request)
        if request["stage"] == "05_draft":
            composition = json.loads(result["content"])
            composition["main_claim"]["text"] += " [E1]"
            result = result | {"content": json.dumps(composition),
                               "usage": {"completion_tokens": 900 + 100 * request["attempt"]}}
        return result

    monkeypatch.setattr(FixtureClient, "model", inline_citations)
    result = dashboard.start(server.NewRun(mode="demo", guided=False, request_id="rejected-draft"))
    assert wait_job(dashboard, result["job"])["status"] == "failed"
    data = dashboard.detail(result["run_id"])
    assert data["manifest"]["pending_stage"] == "05_draft"
    diagnostic = data["diagnostic"]
    assert diagnostic["kind"] == "rejected"
    assert diagnostic["message"] == (
        "Both replies were complete (900 and 1,000 of 4,000 output tokens), so the output-token "
        "budget was not the limit: the stage's checks rejected them. Last reason: Return plain "
        "prose; put citations only in evidence_ids. Retrying asks the model again under the same rules.")
    assert [row["attempt"] for row in diagnostic["attempts"]] == [1, 0]
    assert all(row["note"] == "Rejected: Return plain prose; put citations only in evidence_ids."
               and not row["at_limit"] and row["parse_error"] is None and row["max_tokens"] == 4000
               for row in diagnostic["attempts"])


def test_a_reply_cut_off_at_a_grown_budget_is_a_token_limit(dashboard, monkeypatch):
    from research_pipeline.adapters import FixtureClient

    original_model = FixtureClient.model

    def truncated(client, request):
        if request["stage"] == "05_draft":
            return {"content": '{"title": "Cut off', "usage": {"completion_tokens": request["max_tokens"]}}
        return original_model(client, request)

    run_id = start(dashboard)
    add_subquestions(dashboard, run_id, 2)
    monkeypatch.setattr(FixtureClient, "model", truncated)
    statuses = [action(dashboard, run_id, "approve")["status"] for _ in range(4)]
    assert statuses == ["finished", "finished", "finished", "failed"]
    diagnostic = dashboard.detail(run_id)["diagnostic"]
    assert diagnostic["kind"] == "output_token_limit"
    assert "6,667-token output limit" in diagnostic["message"]
    assert [row["max_tokens"] for row in diagnostic["attempts"]] == [6667, 6667]
    assert all(row["at_limit"] and row["parse_error"] for row in diagnostic["attempts"])


def test_rerun_limit_changes_preserve_previous_settings_and_replay(dashboard):
    run_id = start(dashboard, guided=False)
    original_report = dashboard.artifact(run_id, "report.md")["content"]
    result = dashboard.act(run_id, server.Action(action="rerun", stage="04_evidence",
                                               max_output_tokens=8000, max_model_calls=10,
                                               max_search_calls=7))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    manifest = dashboard.manifest(run_id)
    assert manifest.settings.limits.max_output_tokens == 8000
    assert manifest.settings.limits.model_requests == 10
    assert manifest.settings.limits.search_requests == 7
    previous = json.loads((dashboard.locate(run_id) /
                           "history/dashboard-before-2/manifest.json").read_text())
    assert previous["settings"]["limits"]["max_output_tokens"] == 4000
    assert previous["settings"]["limits"]["model_requests"] == 8
    assert dashboard.artifact(run_id, "report.md")["content"] == original_report
    assert action(dashboard, run_id, "replay")["status"] == "finished"


def test_search_omission_is_saved_metadata_and_rerun_can_raise_cap(dashboard):
    run_id = start(dashboard, max_search_calls=2)
    artifact = dashboard.artifact(run_id, "01_scope/plan.json")
    plan = json.loads(artifact["content"])
    plan["queries"].append("A third focused query")
    dashboard.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(plan),
                                               expected_sha256=artifact["sha256"]))
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    data = dashboard.detail(run_id)
    budget = data["search_budget"]
    assert budget["saved_limit_warning"] and budget["used"] == 2
    assert budget["omitted_queries"] == ["A third focused query"]
    before = dashboard.manifest(run_id).usage.model_dump()
    dashboard.detail(run_id)
    assert dashboard.manifest(run_id).usage.model_dump() == before
    result = dashboard.act(run_id, server.Action(action="rerun", stage="02_discover",
                                               max_search_calls=5))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    budget = dashboard.detail(run_id)["search_budget"]
    assert not budget["saved_limit_warning"]
    assert budget["omitted_queries"] == []
    assert budget["used"] == 3  # Earlier successful searches were reused from recordings.


def test_limit_changes_cannot_silently_modify_an_existing_generation(dashboard):
    run_id = start(dashboard)
    with pytest.raises(ValueError, match="stage rerun"):
        server.Action(action="retry", max_output_tokens=4000)
    with pytest.raises(server.RequestError, match="lower"):
        run_id = start(dashboard, guided=False)
        dashboard.act(run_id, server.Action(action="rerun", stage="04_evidence", max_model_calls=1))


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_published_examples_remain_replayable_with_frozen_contracts(dashboard, topic):
    source = Path(__file__).resolve().parents[1] / "examples" / topic
    copied = server.replay(dashboard.root, source)
    assert copied.manifest.status == "complete"
    assert copied.manifest.usage.external_requests == 0
    assert (copied.run / "report.md").read_bytes() == (source / "report.md").read_bytes()


def test_pause_stops_automatic_mode_at_next_review_gate(dashboard, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    execute = server.Runtime.execute

    def delayed(runtime, *args, **kwargs):
        entered.set()
        assert release.wait(5)
        return execute(runtime, *args, **kwargs)

    monkeypatch.setattr(server.Runtime, "execute", delayed)
    result = dashboard.start(server.NewRun(mode="demo", guided=False, request_id="pause-this-demo"))
    assert entered.wait(5)
    with pytest.raises(server.RequestError, match="current task"):
        dashboard.act(result["run_id"], server.Action(action="approve"))
    dashboard.act(result["run_id"], server.Action(action="pause"))
    release.set()
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    manifest = dashboard.manifest(result["run_id"])
    assert manifest.pending_stage == "01_scope" and manifest.status == "awaiting_review"
    assert manifest.usage.model_requests == 1
    assert dashboard.preferences(dashboard.locate(result["run_id"]))["guided"]


def test_budget_failure_is_exposed_without_network(dashboard):
    result = dashboard.start(server.NewRun(mode="demo", guided=False, max_model_calls=1,
                                          request_id="exhaust-budget"))
    job = wait_job(dashboard, result["job"])
    assert job["status"] == "failed" and "limit is exhausted" in job["error"]
    assert dashboard.detail(result["run_id"])["manifest"]["status"] == "failed"


def test_retry_starts_an_orphaned_queued_run_without_checkpoint(dashboard):
    fixture = json.loads((dashboard.root / "fixtures/architecture.json").read_text())
    run = server.make_run(dashboard.root, server.ResearchBrief(question=fixture["question"]),
                          "demo", server.Settings(), fixture="architecture")
    assert not (run / "checkpoints.sqlite").exists()
    assert action(dashboard, run.name, "retry")["status"] == "finished"
    assert dashboard.manifest(run.name).pending_stage == "01_scope"
    assert dashboard.manifest(run.name).usage.model_requests == 1


def test_restarted_dashboard_resumes_saved_gate_without_repeating_generation(dashboard):
    run_id = start(dashboard)
    restarted = server.Dashboard(dashboard.root)
    try:
        assert action(restarted, run_id, "approve")["status"] == "finished"
        assert restarted.manifest(run_id).pending_stage == "02_discover"
        assert restarted.manifest(run_id).usage.model_requests == 1
    finally:
        restarted.close()


def sparse_read(app, empty=False):
    run_id = start(app)
    action(app, run_id, "approve")
    artifact = app.artifact(run_id, "02_discover/sources.json")
    inventory = json.loads(artifact["content"])
    inventory["sources"] = [] if empty else inventory["sources"][:1]
    inventory["candidates"] = []
    app.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(inventory),
                                          expected_sha256=artifact["sha256"]))
    assert action(app, run_id, "approve")["status"] == "finished"
    return run_id


def test_dashboard_requires_explicit_coverage_reason_before_evidence(dashboard):
    run_id = sparse_read(dashboard)
    data = dashboard.detail(run_id)
    assert data["source_counts"]["usable"] == 1 and not data["summary"]["coverage"]["sufficient"]
    with pytest.raises(PipelineError, match="Coverage is below target"):
        dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"]))
    assert dashboard.manifest(run_id).usage.model_requests == 1
    result = dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"],
                          coverage_decision="continue_limited", coverage_reason="Narrow teaching demonstration.",
                          expected_coverage=data["summary"]["coverage"]["assessment_signature"]))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    assert dashboard.manifest(run_id).pending_stage == "04_evidence"
    assert not dashboard.detail(run_id)["stages"][2]["edited"]  # A decision is not an edit.


def test_dashboard_zero_coverage_cannot_be_approved(dashboard):
    run_id = sparse_read(dashboard, empty=True)
    data = dashboard.detail(run_id)
    with pytest.raises(PipelineError, match="At least one usable"):
        dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"],
                          coverage_decision="continue_limited", coverage_reason="Try anyway",
                          expected_coverage=data["summary"]["coverage"]["assessment_signature"]))
    assert dashboard.manifest(run_id).usage.model_requests == 1


def test_stale_coverage_choice_is_rejected(dashboard):
    run_id = sparse_read(dashboard)
    data = dashboard.detail(run_id)
    with pytest.raises(server.RequestError, match="coverage changed"):
        dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"],
                          coverage_decision="continue_limited", coverage_reason="Narrow demonstration.",
                          expected_coverage="0" * 64))
    assert dashboard.manifest(run_id).pending_stage == "03_read"


def test_dashboard_source_recovery_is_a_bounded_review_choice(dashboard):
    run_id = sparse_read(dashboard)
    data = dashboard.detail(run_id)
    result = dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"],
                          coverage_decision="find_more",
                          expected_coverage=data["summary"]["coverage"]["assessment_signature"]))
    assert wait_job(dashboard, result["job"])["status"] == "finished"
    assert dashboard.manifest(run_id).pending_stage == "02_discover"
    assert dashboard.manifest(run_id).acquisition_round == 1
    assert dashboard.manifest(run_id).usage.model_requests == 1


def test_document_upload_creates_a_copy_without_mutating_original(dashboard):
    run_id = sparse_read(dashboard)
    before = (dashboard.locate(run_id) / "manifest.json").read_bytes()
    result = dashboard.add_document(run_id, server.DocumentUpload(
        filename="extra-source.md", content_base64=base64.b64encode(b"A locally supplied research source.").decode(),
        expected_review=dashboard.detail(run_id)["review_token"],
    ))
    job = wait_job(dashboard, result["job"])
    assert job["status"] == "finished", job
    target = job["target_run_id"]
    assert target != run_id
    assert dashboard.manifest(target).derived_from == run_id
    assert dashboard.manifest(target).pending_stage == "02_discover"
    assert dashboard.manifest(target).usage.model_requests == 0
    assert dashboard.manifest(target).usage.search_requests == 0
    assert (dashboard.locate(run_id) / "manifest.json").read_bytes() == before
    assert list((dashboard.locate(target) / "inputs").glob("*.md"))
    assert action(dashboard, target, "approve")["status"] == "finished"
    assert dashboard.detail(target)["summary"]["coverage"]["sufficient"]


@pytest.mark.parametrize("filename", ["../secret.md", "/etc/passwd", "file.exe", "a\\secret.md"])
def test_upload_rejects_unsafe_names(dashboard, filename):
    run_id = start(dashboard)
    with pytest.raises(server.RequestError, match="filename"):
        dashboard.add_document(run_id, server.DocumentUpload(filename=filename,
                               content_base64=base64.b64encode(b"text").decode(),
                               expected_review=dashboard.detail(run_id)["review_token"]))


def test_legacy_runtime_and_guarded_copy_preserve_saved_data(dashboard):
    from research_pipeline.compat import V1_HASH, legacy_module

    old = legacy_module()
    fixture = json.loads((dashboard.root / "fixtures/architecture.json").read_text())
    path = old.make_run(dashboard.root, old.ResearchBrief(question=fixture["question"]),
                        "demo", old.Settings(), fixture="architecture")
    runtime = server.Runtime(dashboard.root, path)
    runtime.execute(auto_approve=True)
    assert runtime.manifest.implementation_sha256 == V1_HASH
    assert runtime.manifest.status == "complete"
    before = (path / "report.md").read_bytes()
    assert not dashboard.detail(path.name)["guardrails"]
    result = dashboard.act(path.name, server.Action(action="guarded_copy"))
    job = wait_job(dashboard, result["job"])
    assert job["status"] == "finished", job
    target = job["target_run_id"]
    assert dashboard.detail(target)["guardrails"]
    assert dashboard.manifest(target).usage.model_requests == 0
    assert dashboard.manifest(target).usage.search_requests == 0
    assert (path / "report.md").read_bytes() == before
    assert server.replay(dashboard.root, path).manifest.status == "complete"


@pytest.mark.parametrize("path", ["../.env", ".env", "/etc/passwd", "01_scope/../../.env",
                                 "checkpoint.sqlite", "history/report.md"])
def test_artifact_boundaries(dashboard, path):
    run_id = start(dashboard)
    with pytest.raises((server.RequestError, PipelineError)):
        dashboard.artifact(run_id, path)


def test_icm_view_shows_frozen_layers_and_declared_inputs(dashboard, workspace):
    run_id = start(dashboard)
    scope = dashboard.icm(run_id, "01_scope")
    assert scope["frozen"] and scope["model"] and scope["bundle"] == "factory/1/0-01_scope.json"
    assert [layer["content"].splitlines()[0] for layer in scope["layers"]] == [
        "# Workspace identity — ICM layer 0", "# Workspace routing — ICM layer 1",
        "# Scope — ICM layer 2", "# Research policy — ICM layer 3",
    ]
    rows = {row["path"]: row for row in scope["inputs"]}
    assert rows["references/research-policy.md"]["delivery"] == "System message, layer 3"
    assert rows["brief.json"]["role"] == "working" and rows["brief.json"]["saved"]

    # The view shows what the stage received: editing its contract afterwards changes nothing.
    contract = workspace / "stages/01_scope/CONTEXT.md"
    contract.write_text(contract.read_text().replace("# Scope — ICM layer 2", "# Edited contract"))
    assert dashboard.icm(run_id, "01_scope")["layers"][2]["content"].startswith("# Scope — ICM layer 2")

    evidence = dashboard.icm(run_id, "04_evidence")
    assert not evidence["frozen"] and evidence["bundle"] is None
    roles = {row["path"]: (row["role"], row["delivery"]) for row in evidence["inputs"]}
    assert roles["03_read/documents.json"] == ("mechanical", "Python only; never sent to the model")
    assert roles["04_evidence/passages.json"] == ("working", "Data message, marked untrusted (layer 4)")
    discover = dashboard.icm(run_id, "02_discover")
    assert not discover["model"]
    assert {row["delivery"] for row in discover["inputs"] if row["role"] == "working"} == {"Read by Python"}
    for stage in ("07_publish", "../stages", ""):
        with pytest.raises(server.RequestError):
            dashboard.icm(run_id, stage)


def test_symlink_cannot_expose_unrelated_files(dashboard, workspace):
    run_id = start(dashboard)
    unrelated = workspace / "private.txt"
    unrelated.write_text("Do not expose")
    (dashboard.locate(run_id) / "01_scope/escape.txt").symlink_to(unrelated)
    with pytest.raises(PipelineError):
        dashboard.artifact(run_id, "01_scope/escape.txt")


def test_api_values_are_scrubbed(dashboard, monkeypatch):
    secret = "test-credential-that-must-stay-private"
    monkeypatch.setenv("HF_TOKEN", secret)
    run_id = start(dashboard)
    path = dashboard.locate(run_id) / "01_scope/note.md"
    path.write_text(f"A source tried to leak {secret}")
    assert secret not in json.dumps(dashboard.artifact(run_id, "01_scope/note.md"))
    assert dashboard.state()["credentials"]["hugging_face"] is True
    assert secret not in json.dumps(dashboard.state())


def test_loopback_http_requires_session_and_same_origin(dashboard):
    httpd = server.DashboardServer(("127.0.0.1", 0), dashboard)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]

    def request(method, path, body=None, **headers):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        client.request(method, path, body=json.dumps(body) if body is not None else None,
                       headers=headers)
        response = client.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        client.close()
        return result

    try:
        status, headers, body = request("GET", "/")
        assert status == 200 and dashboard.token.encode() in body
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        script_status, script_headers, script_body = request("GET", "/relay.js")
        assert script_status == 200
        assert script_headers["Content-Type"].startswith("text/javascript")
        assert script_body == (server.STATIC / "relay.js").read_bytes()
        assert request("GET", "/api/state")[0] == 403
        auth = {"X-Dashboard-Token": dashboard.token}
        assert request("GET", "/api/state", **auth)[0] == 200
        assert request("GET", "/api/state", Host="attacker.example", **auth)[0] == 403
        assert request("GET", "/api/state", Origin="https://attacker.example", **auth)[0] == 403
        payload = {"mode": "demo", "request_id": "http-demo-test"}
        assert request("POST", "/api/runs", payload, **auth)[0] == 403
        auth.update(Origin=f"http://127.0.0.1:{port}", **{"Content-Type": "application/json"})
        status, _, body = request("POST", "/api/runs", payload, **auth)
        assert status == 202
        result = json.loads(body)
        assert wait_job(dashboard, result["job"])["status"] == "finished"
        status, _, body = request("GET", f"/api/runs/{result['run_id']}/icm?stage=01_scope", **auth)
        assert status == 200 and json.loads(body)["layers"][0]["source"] == "IDENTITY.md"
        assert request("GET", f"/api/runs/{result['run_id']}/icm?stage=../.env", **auth)[0] == 404
        assert request("GET", "/.env", **auth)[0] == 404
        assert request("GET", "/api/runs/not-a-run", **auth)[0] == 404
        assert request("POST", "/api/history/remove", {"run_ids": []}, **auth)[0] == 422
        status, _, body = request("POST", "/api/history/remove", {"run_ids": [result["run_id"]]}, **auth)
        assert status == 200 and json.loads(body)["removed"] == [result["run_id"]]
        assert request("GET", f"/api/runs/{result['run_id']}", **auth)[0] == 404
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)


TAILNET_NAME = "mac.example-tailnet.ts.net"


@contextlib.contextmanager
def http_dashboard(app, allowed_hosts=()):
    httpd = server.DashboardServer(("127.0.0.1", 0), app, allowed_hosts)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]

    def request(method, path, body=None, **headers):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        client.request(method, path, body=json.dumps(body) if body is not None else None,
                       headers=headers)
        response = client.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        client.close()
        return result

    try:
        yield request, port
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)


def test_allowed_host_serves_the_dashboard_and_same_origin_changes_over_https(dashboard):
    with http_dashboard(dashboard, [TAILNET_NAME]) as (request, port):
        auth = {"X-Dashboard-Token": dashboard.token}
        status, _, body = request("GET", "/", Host=TAILNET_NAME)
        assert status == 200 and dashboard.token.encode() in body
        assert request("GET", "/api/state", Host=TAILNET_NAME, **auth)[0] == 200
        same_origin = {"Origin": f"https://{TAILNET_NAME}"}
        assert request("GET", "/api/state", Host=TAILNET_NAME, **same_origin, **auth)[0] == 200
        assert request("GET", "/api/state", **auth)[0] == 200  # Loopback still works.
        status, headers, body = request("GET", "/manifest.webmanifest", Host=TAILNET_NAME)
        assert status == 200 and headers["Content-Type"].startswith("application/manifest+json")
        manifest = json.loads(body)
        assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
        for icon in manifest["icons"]:
            status, headers, image = request("GET", icon["src"], Host=TAILNET_NAME)
            assert status == 200 and headers["Content-Type"] == "image/png"
            assert image.startswith(b"\x89PNG\r\n\x1a\n")
        post = {**auth, **same_origin, "Content-Type": "application/json"}
        payload = {"mode": "demo", "request_id": "allowed-host-demo"}
        status, _, body = request("POST", "/api/runs", payload, Host=TAILNET_NAME, **post)
        assert status == 202
        assert wait_job(dashboard, json.loads(body)["job"])["status"] == "finished"


@pytest.mark.parametrize("host, origin", [
    ("attacker.example", None),
    ("other.example-tailnet.ts.net", None),
    (f"evil.{TAILNET_NAME}", None),  # No wildcards: a subdomain is a different host.
    (f"{TAILNET_NAME}:8443", None),
    (f"{TAILNET_NAME}.attacker.example", None),
    (TAILNET_NAME, f"http://{TAILNET_NAME}"),  # Only the HTTPS origin is allowed.
    (TAILNET_NAME, "https://attacker.example"),
    (TAILNET_NAME, f"https://{TAILNET_NAME}.attacker.example"),
    (TAILNET_NAME, "null"),
])
def test_allowed_host_still_refuses_other_hosts_and_origins(dashboard, host, origin):
    with http_dashboard(dashboard, [TAILNET_NAME]) as (request, _):
        headers = {"Host": host, "X-Dashboard-Token": dashboard.token}
        if origin:
            headers["Origin"] = origin
        assert request("GET", "/api/state", **headers)[0] == 403
        assert request("GET", "/", **headers)[0] == 403


def test_allowed_host_refuses_changes_from_any_other_origin(dashboard):
    with http_dashboard(dashboard, [TAILNET_NAME]) as (request, port):
        post = {"X-Dashboard-Token": dashboard.token, "Content-Type": "application/json"}
        payload = {"mode": "demo", "request_id": "cross-origin-demo"}
        loopback, tailnet = f"127.0.0.1:{port}", TAILNET_NAME
        for host, origin in [
            (tailnet, None),  # A browser always sends Origin on a same-origin POST.
            (tailnet, f"http://{loopback}"),  # Allowed origins, but not this host's.
            (tailnet, f"http://localhost:{port}"),
            (loopback, f"https://{tailnet}"),
            (tailnet, "https://attacker.example"),
        ]:
            headers = {**post, "Host": host, **({"Origin": origin} if origin else {})}
            assert request("POST", "/api/runs", payload, **headers)[0] == 403, (host, origin)
        assert dashboard.state()["runs"] == []


def test_default_dashboard_refuses_a_tailnet_name(dashboard):
    with http_dashboard(dashboard) as (request, port):
        auth = {"X-Dashboard-Token": dashboard.token}
        assert request("GET", "/", Host=TAILNET_NAME)[0] == 403
        assert request("GET", "/api/state", Host=TAILNET_NAME, **auth)[0] == 403
        assert request("GET", "/api/state", Origin=f"https://{TAILNET_NAME}", **auth)[0] == 403
        assert request("GET", "/api/state", Origin=f"https://127.0.0.1:{port}", **auth)[0] == 403


class FakeDevice:
    """Stands in for the iPhone app's Keychain and share sheet."""

    def __init__(self, monkeypatch):
        self.monkeypatch, self.keychain, self.shared, self.fail = monkeypatch, {}, [], False

    def capabilities(self):
        return {"keys": True, "share": True}

    def save_keys(self, changes):
        for variable, value in changes.items():
            if value is None:
                self.keychain.pop(variable, None)
                self.monkeypatch.delenv(variable, raising=False)
            else:
                self.keychain[variable] = value
                self.monkeypatch.setenv(variable, value)

    def share_pdf(self, title):
        if self.fail:
            raise RuntimeError("no window")
        self.shared.append(("pdf", title))

    def share_file(self, name, content):
        self.shared.append(("file", name, content))


@pytest.fixture
def device_dashboard(workspace, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    monkeypatch.setattr("research_pipeline.engine.LiveClient", None)
    device = FakeDevice(monkeypatch)
    app = server.Dashboard(workspace, native=device)
    yield app, device
    app.close()


NATIVE_ROUTES = [("/api/native/keys", {"hugging_face": "hf_desktop_key_123"}),
                 ("/api/native/pdf", {"title": "Report"}),
                 ("/api/native/file", {"name": "report.md", "content": "# Report"})]


def test_desktop_dashboard_offers_no_key_entry_or_device_sharing(dashboard, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    assert dashboard.native is None and "native" not in dashboard.state()
    with http_dashboard(dashboard) as (request, port):
        post = {"X-Dashboard-Token": dashboard.token, "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json"}
        for path, payload in NATIVE_ROUTES:
            status, _, body = request("POST", path, payload, **post)
            assert (status, json.loads(body)) == (404, {"error": "Not found."}), path
            assert request("POST", path, {"unexpected": True}, **post)[0] == 404
    assert "HF_TOKEN" not in os.environ
    assert dashboard.state()["credentials"] == {"hugging_face": False, "serpapi": False}


def test_device_keys_need_the_session_token_and_same_origin(device_dashboard):
    app, device = device_dashboard
    with http_dashboard(app) as (request, port):
        same_origin = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
        token = {"X-Dashboard-Token": app.token}
        for path, payload in NATIVE_ROUTES:
            assert request("POST", path, payload, **same_origin)[0] == 403
            assert request("POST", path, payload, **same_origin,
                           **{"X-Dashboard-Token": "stale"})[0] == 403
            assert request("POST", path, payload, **token, **{"Content-Type": "application/json"})[0] == 403
            assert request("POST", path, payload, **token, **{**same_origin,
                           "Origin": "https://attacker.example"})[0] == 403
            assert request("POST", path, payload, **token, **same_origin,
                           Host="attacker.example")[0] == 403
    assert device.keychain == {} and device.shared == []


def test_device_keys_are_kept_by_the_device_and_never_echoed_or_saved_in_runs(
        device_dashboard, workspace):
    app, device = device_dashboard
    hugging_face, serpapi = "hf_device_secret_value_0123456789", "serpapi-device-secret-0123456789"
    assert app.state()["native"] == {"keys": True, "share": True}
    assert app.state()["credentials"] == {"hugging_face": False, "serpapi": False}
    with http_dashboard(app) as (request, port):
        post = {"X-Dashboard-Token": app.token, "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json"}
        status, _, body = request("POST", "/api/native/keys",
                                  {"hugging_face": f"  {hugging_face}\n", "serpapi": serpapi}, **post)
        assert status == 200
        assert json.loads(body) == {"credentials": {"hugging_face": True, "serpapi": True}}
        assert device.keychain == {"HF_TOKEN": hugging_face, "SERPAPI_API_KEY": serpapi}
        state = request("GET", "/api/state", **post)[2]
        assert json.loads(state)["credentials"] == {"hugging_face": True, "serpapi": True}
        assert hugging_face.encode() not in state and serpapi.encode() not in state
        run_id = start(app, guided=False)  # A full demo run with keys loaded writes runs/.
        assert app.detail(run_id)["manifest"]["status"] == "complete"
        status, _, body = request("POST", "/api/native/keys", {"serpapi": ""}, **post)
        assert json.loads(body)["credentials"] == {"hugging_face": True, "serpapi": False}
        # A removed key leaves the environment; an empty value would make scrub() hide everything.
        assert "SERPAPI_API_KEY" not in os.environ
        assert device.keychain == {"HF_TOKEN": hugging_face}
    for path in workspace.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert hugging_face.encode() not in data and serpapi.encode() not in data, path


@pytest.mark.parametrize("payload", [
    {}, {"hugging_face": None}, {"hugging_face": "short"}, {"hugging_face": "has a space inside"},
    {"serpapi": "line\nbreak-in-the-middle"}, {"serpapi": "x" * 513}, {"serpapi": "naïve-key-value"},
    {"hugging_face": "hf_valid_key_value", "other": "x"}, {"hugging_face": 12345678},
])
def test_device_rejects_malformed_keys_without_touching_the_keychain(device_dashboard, payload):
    app, device = device_dashboard
    with pytest.raises(server.ValidationError):
        app.native_request("keys", payload)
    assert device.keychain == {}


def test_device_keys_cannot_change_during_a_stage(device_dashboard):
    app, device = device_dashboard
    app.jobs["busy"] = {"id": "busy", "run_id": "r", "target_run_id": "r", "status": "running",
                        "pause": threading.Event()}
    with pytest.raises(server.RequestError, match="Wait for the current stage") as error:
        app.native_request("keys", {"hugging_face": "hf_valid_key_value"})
    assert error.value.status == 409 and device.keychain == {}


def test_device_shares_pdf_and_files_by_name_only(device_dashboard):
    app, device = device_dashboard
    with http_dashboard(app) as (request, port):
        post = {"X-Dashboard-Token": app.token, "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json"}
        assert request("POST", "/api/native/pdf", {"title": "Trees - Research Relay"}, **post)[0] == 200
        assert request("POST", "/api/native/file", {"name": "report.md", "content": "# Trees"}, **post)[0] == 200
        assert device.shared == [("pdf", "Trees - Research Relay"), ("file", "report.md", "# Trees")]
        for name in ["../report.md", "/etc/passwd", "a/b.md", ".env", "a\\b.md", ""]:
            assert request("POST", "/api/native/file", {"name": name, "content": "x"}, **post)[0] == 422
        large = {"name": "report.md", "content": "é" * 100_000}  # 600 kB as escaped JSON.
        assert request("POST", "/api/native/file", large, **post)[0] == 200
        device.fail = True
        status, _, body = request("POST", "/api/native/pdf", {"title": "Trees"}, **post)
        assert (status, json.loads(body)) == (500, {"error": "This device could not share the PDF."})
    assert len(device.shared) == 3


@pytest.mark.parametrize("value, expected", [
    ("Mac.Example-Tailnet.TS.net", "mac.example-tailnet.ts.net"),
    (" mac.example-tailnet.ts.net ", "mac.example-tailnet.ts.net"),
    ("mac.example-tailnet.ts.net:8443", "mac.example-tailnet.ts.net:8443"),
])
def test_allow_host_accepts_one_exact_name(value, expected):
    assert server.allowed_host(value) == expected


@pytest.mark.parametrize("value", [
    "", "*", "*.ts.net", "https://mac.ts.net", "mac.ts.net/", "mac.ts.net:443", "mac.ts.net:0",
    "mac.ts.net:70000", "user@mac.ts.net", "mac..ts.net", "-mac.ts.net", "mac.ts.net.",
    "mac.ts.net, other.ts.net", "mac_ts.net",
])
def test_allow_host_refuses_patterns_and_urls(value):
    with pytest.raises(argparse.ArgumentTypeError):
        server.allowed_host(value)


def test_bad_draft_is_rejected_before_resuming_and_remains_editable(dashboard):
    run_id = start(dashboard)
    for _ in range(4):
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    run = dashboard.locate(run_id)
    path = run / "05_draft/draft.md"
    path.write_text(path.read_text().replace("## Conclusion", "## Deleted conclusion"))
    before = dashboard.manifest(run_id).usage.model_dump()
    data = dashboard.detail(run_id)
    with pytest.raises(PipelineError, match="Report checks failed"):
        dashboard.act(run_id, server.Action(action="approve", expected_review=data["review_token"]))
    assert dashboard.manifest(run_id).status == "awaiting_review"
    assert "05_draft/draft.md" in dashboard.detail(run_id)["editable"]
    assert dashboard.manifest(run_id).usage.model_dump() == before


def edit_json(app, run_id, path, change):
    artifact = app.artifact(run_id, path)
    data = json.loads(artifact["content"])
    change(data)
    app.edit(run_id, server.EditArtifact(path=path, content=json.dumps(data),
                                         expected_sha256=artifact["sha256"]))


def test_running_stage_is_not_labelled_edited_by_the_previous_handoff(dashboard):
    run_id = start(dashboard)
    edit_json(dashboard, run_id, "01_scope/plan.json",
              lambda plan: plan.update(question="My reviewed research question"))
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    # The state a poll sees while Discover works: initial hashes still describe Scope.
    path = dashboard.locate(run_id) / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["status"] = "running"
    manifest["initial_hashes"] = manifest["reviews"][-1]["before_hashes"]
    write_json(path, manifest)
    stages = dashboard.detail(run_id)["stages"]
    assert [stage["edited"] for stage in stages] == [True, False, False, False, False, False]
    assert stages[1]["status"] == "running"


def test_queued_stage_is_not_labelled_edited_by_an_earlier_generation(dashboard):
    run_id = start(dashboard)
    while dashboard.manifest(run_id).pending_stage != "04_evidence":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    edit_json(dashboard, run_id, "04_evidence/evidence.json",
              lambda evidence: evidence["gaps"].append("A gap added by the reviewer."))
    assert action(dashboard, run_id, "approve")["status"] == "finished"
    assert dashboard.detail(run_id)["stages"][3]["edited"]
    assert action(dashboard, run_id, "rerun", stage="02_discover")["status"] == "finished"
    evidence = dashboard.detail(run_id)["stages"][3]
    assert evidence["status"] == "queued" and not evidence["edited"]


def test_detail_never_shows_a_running_run_without_its_finishing_task(dashboard, monkeypatch):
    run_id = start(dashboard)
    path = dashboard.locate(run_id) / "manifest.json"
    manifest = json.loads(path.read_text())
    write_json(path, manifest | {"status": "running"})
    job = next(iter(dashboard.jobs.values()))
    job["status"] = "running"
    read_manifest = dashboard.manifest

    def finish_after_read(requested):
        result = read_manifest(requested)
        job["status"] = "finished"
        return result

    monkeypatch.setattr(dashboard, "manifest", finish_after_read)
    data = dashboard.detail(run_id)
    assert data["manifest"]["status"] == "running"
    assert data["jobs"][-1]["status"] == "running"


def test_file_listing_survives_a_rerun_archiving_files(dashboard, monkeypatch):
    run_id = start(dashboard)
    run = dashboard.locate(run_id)
    resolve = dashboard.artifact_path

    def archived_meanwhile(root, relative):
        path = resolve(root, relative)
        return run / "archived-meanwhile.json" if relative == "01_scope/plan.json" else path

    monkeypatch.setattr(dashboard, "artifact_path", archived_meanwhile)
    paths = {file["path"] for file in dashboard.files(run)}
    assert "01_scope/plan.json" not in paths and "brief.json" in paths


def test_short_source_text_is_flagged_without_blocking_review(dashboard):
    run_id = start(dashboard)
    while dashboard.manifest(run_id).pending_stage != "03_read":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    data = dashboard.detail(run_id)
    assert data["source_counts"]["short"] == 0  # Authored fixtures are brief on purpose.
    run = dashboard.locate(run_id)
    banner = "Skip to main content. This site uses cookies."
    documents = json.loads((run / "03_read/documents.json").read_text())
    for document in documents["documents"]:
        for key in ("quality", "topic_words", "topic_words_found"):
            del document["source"][key]  # Runs made before quality was measured.
    first, second = documents["documents"][:2]
    first["segments"] = [first["segments"][0] | {"text": banner}]
    second["segments"] = [second["segments"][0] | {"text": "Long source text. " * 100}]
    write_json(run / "03_read/documents.json", documents)
    text = dashboard.source_text(run, authored=False)
    assert text[first["source"]["id"]] == {
        "characters": len(banner), "short": True, "off_topic": False, "topic_words": 0,
        "topic_words_found": 0, "opening": banner, "usable": True,
        "selected": [first["segments"][0]["id"]], "pinned": []}
    assert not text[second["source"]["id"]]["short"]
    assert not any(item["short"] for item in dashboard.source_text(run, authored=True).values())


def test_thin_sources_are_shown_as_not_counted_in_newer_runs(dashboard):
    run_id = start(dashboard)
    while dashboard.manifest(run_id).pending_stage != "03_read":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    run = dashboard.locate(run_id)
    documents = json.loads((run / "03_read/documents.json").read_text())
    for document in documents["documents"]:
        document["source"]["quality"] = "thin"
    write_json(run / "03_read/documents.json", documents)
    counts = dashboard.detail(run_id)["source_counts"]
    total = len(documents["documents"])
    assert (counts["usable"], counts["short"], counts["readable"]) == (0, total, total)


def test_off_topic_sources_are_shown_as_not_matching_and_not_counted(dashboard):
    run_id = start(dashboard)
    while dashboard.manifest(run_id).pending_stage != "03_read":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    run = dashboard.locate(run_id)
    documents = json.loads((run / "03_read/documents.json").read_text())
    first = documents["documents"][0]
    first["source"] |= {"quality": "off_topic", "topic_words": 19, "topic_words_found": 4}
    write_json(run / "03_read/documents.json", documents)
    text = dashboard.source_text(run, authored=True)[first["source"]["id"]]
    assert text["off_topic"] and not text["short"] and not text["usable"]
    assert (text["topic_words_found"], text["topic_words"]) == (4, 19)
    assert text["opening"] == " ".join(s["text"] for s in first["segments"])[:240]
    counts = dashboard.detail(run_id)["source_counts"]
    total = len(documents["documents"])
    assert (counts["usable"], counts["off_topic"], counts["readable"]) == (total - 1, 1, total)


def test_draft_and_its_citations_are_available_at_the_draft_gate(dashboard):
    run_id = start(dashboard)
    assert dashboard.detail(run_id)["draft"] is None
    while dashboard.manifest(run_id).pending_stage != "05_draft":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    draft = dashboard.detail(run_id)["draft"]
    assert draft["content"] == dashboard.artifact(run_id, "05_draft/draft.md")["content"]
    assert draft["traceability"]["issues"] == []
    item = draft["traceability"]["items"][0]
    assert item["claim"] and item["excerpt"] in item["segment_text"] and item["source"]["title"]


def history(app, name, *run_ids):
    change = server.HistoryChange(run_ids=list(run_ids))
    return {"remove": app.remove_runs, "restore": app.restore_runs, "purge": app.purge_runs}[name](change)


def test_history_cleanup_removes_restores_and_purges_runs(dashboard, workspace):
    kept, dropped = start(dashboard, guided=False), start(dashboard, guided=False, fixture="urban-trees")
    question = dashboard.detail(kept)["question"]
    assert history(dashboard, "remove", kept, dropped) == {"removed": [kept, dropped], "skipped": []}
    state = dashboard.state()
    assert not {kept, dropped} & {run["run_id"] for run in state["runs"]}
    assert {item["run_id"]: item["question"] for item in state["removed"]}[kept] == question
    assert all(item["removed_at"] for item in state["removed"])
    with pytest.raises(server.RequestError):
        dashboard.detail(kept)

    assert history(dashboard, "restore", kept)["restored"] == [kept]
    assert dashboard.detail(kept)["manifest"]["status"] == "complete"
    assert not (workspace / "runs/.trash" / f"{kept}.json").exists()
    # Purge reaches only removed runs, never one still in the history.
    assert history(dashboard, "purge", kept)["skipped"][0]["reason"] == "It is not among the removed runs."
    assert history(dashboard, "purge", dropped)["deleted"] == [dropped]
    assert not (workspace / "runs/.trash" / dropped).exists()
    assert dashboard.state()["removed"] == [] and (workspace / "runs" / kept / "manifest.json").exists()
    assert history(dashboard, "restore", "../" + kept)["skipped"][0]["reason"] == "Invalid run ID."


def test_history_cleanup_keeps_runs_that_are_busy_or_still_read(dashboard):
    run_id = start(dashboard, guided=False)
    dashboard.jobs["busy"] = {"id": "busy", "run_id": run_id, "target_run_id": run_id,
                              "status": "running", "pause": threading.Event()}
    assert history(dashboard, "remove", run_id)["skipped"][0]["reason"] == "It has a task running or queued."
    del dashboard.jobs["busy"]

    replayed = action(dashboard, run_id, "replay")["target_run_id"]
    manifest = dashboard.manifest(replayed)
    manifest.status = "failed"  # An unfinished replay still reads its source run's reviewed edits.
    write_json(dashboard.locate(replayed) / "manifest.json", manifest)
    result = history(dashboard, "remove", run_id)
    assert result["removed"] == [] and "replay" in result["skipped"][0]["reason"]
    # Removing both moves the replay first, so the pair leaves together.
    assert history(dashboard, "remove", run_id, replayed)["removed"] == [replayed, run_id]


def mark_pick(app, run_id):
    artifact = app.artifact(run_id, "02_discover/sources.json")
    inventory = json.loads(artifact["content"])
    inventory["sources"][-1]["reviewer_pick"] = True
    app.edit(run_id, server.EditArtifact(path=artifact["path"], content=json.dumps(inventory),
                                         expected_sha256=artifact["sha256"]))
    return inventory["sources"][-1]["id"]


def test_reviewer_picks_are_saved_for_new_runs_and_refused_by_older_ones(dashboard):
    import importlib

    from research_pipeline.compat import legacy_module
    run_id = start(dashboard)
    action(dashboard, run_id, "approve")
    picked = mark_pick(dashboard, run_id)
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    evidence = json.loads(dashboard.artifact(run_id, "04_evidence/evidence.json")["content"])
    cited = [item["id"] for item in evidence["items"] if item["source_id"] == picked]
    report = dashboard.artifact(run_id, "report.md")["content"]
    assert cited and any(f"[{eid}]" in report for eid in cited)
    # The dashboard only offers picks from schema 5, because older runs reject the field.
    models = importlib.import_module("research_pipeline.legacy.v4.models")
    question = json.loads((dashboard.root / "fixtures/architecture.json").read_text())["question"]
    run = legacy_module("v4").make_run(dashboard.root, models.ResearchBrief(question=question), "demo",
                                       models.Settings(), fixture="architecture")
    server.Runtime(dashboard.root, run).execute()
    action(dashboard, run.name, "approve")
    with pytest.raises(PipelineError):
        mark_pick(dashboard, run.name)


def test_each_step_shows_its_model_calls_tokens_cost_searches_and_downloads(workspace, monkeypatch):
    from test_acquisition import guarded_run

    from research_pipeline.adapters import FixtureClient
    scripted = FixtureClient.model

    def priced(self, request):
        return scripted(self, request) | {"usage": {"prompt_tokens": 100, "completion_tokens": 20,
                                                     "cost": 0.0005}}

    monkeypatch.setattr(FixtureClient, "model", priced)
    runtime, downloads, _ = guarded_run(workspace, monkeypatch)
    # A download record is read from its end, so a large body costs nothing to count.
    big = next(path for path in (runtime.run / "recordings").glob("*.json")
               if json.loads(path.read_text())["kind"] == "fetch")
    record = json.loads(big.read_text())
    record["response"]["data"]["body"] = "A" * 2_000_000
    write_json(big, record)
    app = server.Dashboard(workspace)
    usage = app.step_usage(runtime.run, runtime.manifest)
    steps = {step["stage"]: step for step in usage["steps"]}
    assert steps["01_scope"] | {"cost": round(steps["01_scope"]["cost"], 6)} == {
        "generation": 1, "round": 0, "stage": "01_scope", "approved": True, "model_calls": 1,
        "retries": 0, "prompt_tokens": 100, "completion_tokens": 20, "cost": 0.0005, "unpriced": 0,
        "searches": 0, "downloads": 0}
    assert steps["02_discover"]["searches"] == runtime.manifest.usage.search_requests > 0
    assert steps["03_read"]["downloads"] == len(downloads) == 3
    assert not steps["03_read"]["approved"] and steps["02_discover"]["approved"]
    assert usage["total"]["search_price"] is None
    monkeypatch.setenv("SERPAPI_COST_PER_SEARCH", "0.015")
    assert app.step_usage(runtime.run, runtime.manifest)["total"]["search_price"] == 0.015
    assert app.detail(runtime.run.name)["step_usage"]["total"]["downloads"] == 3


def test_engine_notes_the_dashboard_rewrites_still_use_the_same_words():
    """app.js says these engine notes in everyday words. If one changes, update PLAIN or READER."""
    root = Path(__file__).resolve().parents[1]
    engine = "".join(path.read_text() for path in sorted((root / "src/research_pipeline").glob("*.py")))
    app = (root / "dashboard/static/app.js").read_text()
    for phrase, pattern in [
        ("segments omitted by lexical context selection.", r"segments omitted by lexical context selection\."),
        ("## Pipeline audit", "## Pipeline audit"),
        ("## Processing limitations", "## Processing limitations"),
        ("Unperformed follow-up suggestion: ", "Unperformed follow-up suggestion: "),
        ("normalized segment ", "normalized segment "),
        ("No extractable text; the file may be empty or require OCR.",
         r"No extractable text; the file may be empty or require OCR\."),
        ("Citation checks verify identifiers and exact quotations.",
         r"Citation checks verify identifiers and exact quotations\."),
        ("Source-count and origin checks are baselines; relevance and evidential support require review.",
         r"Source-count and origin checks are baselines; relevance and evidential support require "
         r"review\."),
        ("is not cited in the report.", r"is not cited in the report\."),
    ]:
        assert phrase in engine, phrase
        assert pattern in app, pattern


def test_a_follow_up_question_is_traced_from_its_sources_to_the_report(dashboard):
    run_id, _ = followup_with_reviewed_evidence(dashboard)
    data = dashboard.detail(run_id)
    question = "one targeted fixture follow-up"
    assert data["summary"]["sources"]["follow_ups"] == [
        {"id": "F1", "question": question, "raised_in_round": 0}]
    found = [source["id"] for source in data["summary"]["sources"]["sources"]
             if question in source["discovery_queries"]]
    assert len(found) == 1
    items = data["summary"]["evidence"]["items"]
    answers = [item["id"] for item in items if item["answers"] == ["F1"]]
    assert answers and {item["source_id"] for item in items if item["id"] in answers} == set(found)
    while dashboard.manifest(run_id).status != "complete":
        assert action(dashboard, run_id, "approve")["status"] == "finished"
    report = dashboard.artifact(run_id, "report.md")
    assert [item["id"] for item in report["traceability"]["follow_ups"]] == ["F1"]
    assert [item["id"] for item in report["traceability"]["items"] if item["answers"] == ["F1"]] == answers
    assert "- ◆ **F1**: one targeted fixture follow-up" in report["content"]
    assert dashboard.detail(run_id)["draft"]["traceability"]["follow_ups"][0]["question"] == question
