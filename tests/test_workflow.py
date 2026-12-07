import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from research_pipeline.engine import Runtime, replay, rerun
from research_pipeline.models import Settings
from research_pipeline.storage import PipelineError, read_json, write_json


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_demo_and_replay_are_offline_and_report_is_identical(new_run, workspace, monkeypatch, topic):
    def forbidden(*args, **kwargs):
        raise AssertionError("No network client should be constructed")
    monkeypatch.setattr("research_pipeline.engine.LiveClient", forbidden)
    runtime = new_run(topic)
    runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert len(runtime.manifest.reviews) == 6
    assert runtime.manifest.usage.model_requests == 4
    assert runtime.manifest.usage.external_requests == 0
    assert set(runtime.manifest.live_integrations.values()) == {"unverified"}
    assert "SCRIPTED OFFLINE FIXTURE" in (runtime.run / "report.md").read_text()
    copied = replay(workspace, runtime.run)
    assert copied.manifest.status == "complete"
    assert copied.manifest.usage.model_requests == 0
    assert copied.manifest.usage.search_requests == 0
    assert copied.manifest.usage.external_requests == 0
    for filename in ("report.md", "04_evidence/evidence.json", "03_read/documents.json"):
        assert (copied.run / filename).read_bytes() == (runtime.run / filename).read_bytes()


def test_separate_process_resumes_and_does_not_repeat_model_call(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    assert runtime.manifest.pending_stage == "01_scope"
    plan = runtime.run / "01_scope/plan.json"
    payload = read_json(plan)
    payload["question"] = "A human-edited research question"
    write_json(plan, payload)
    env = os.environ | {
        "RESEARCH_WORKSPACE": str(workspace),
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
    }
    process = subprocess.run(
        [sys.executable, "-m", "research_pipeline.cli", "review", runtime.manifest.run_id,
         "--approve", "--auto-approve"], env=env, capture_output=True, text=True,
    )
    assert process.returncode == 0, process.stderr
    resumed = Runtime(workspace, runtime.run)
    assert resumed.manifest.status == "complete"
    assert resumed.manifest.usage.model_requests == 4
    assert "# A human-edited research question" in (runtime.run / "report.md").read_text()
    review = resumed.manifest.reviews[0]
    assert review.before_hashes != review.after_hashes
    assert (replay(workspace, runtime.run).run / "report.md").read_bytes() == (
        runtime.run / "report.md"
    ).read_bytes()


def test_edit_evidence_and_source_markdown_are_consumed(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    for _ in range(2):
        runtime = Runtime(workspace, runtime.run)
        runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "03_read"
    path = next((runtime.run / "03_read/texts").glob("*.md"))
    path.write_text(path.read_text().replace("SYNTHETIC TEACHING SOURCE.", "EDITED TEACHING SOURCE."))
    runtime = Runtime(workspace, runtime.run)
    runtime.execute(resume=True)
    assert "EDITED TEACHING SOURCE" in (runtime.run / "03_read/documents.json").read_text()
    evidence_path = runtime.run / "04_evidence/evidence.json"
    evidence = read_json(evidence_path)
    evidence["items"][0]["claim"] = "A human-reviewed claim"
    write_json(evidence_path, evidence)
    runtime = Runtime(workspace, runtime.run)
    runtime.execute(resume=True, auto_approve=True)
    assert "A human-reviewed claim" in (runtime.run / "report.md").read_text()


def test_rerun_preserves_history_invalidates_exports_and_accepts_new_instructions(new_run, workspace):
    runtime = new_run()
    runtime.execute(auto_approve=True)
    old_report = (runtime.run / "report.md").read_bytes()
    contract = workspace / "stages/05_draft/CONTEXT.md"
    contract.write_text(contract.read_text() + "\nPrefer shorter explanations.\n")
    newer = rerun(workspace, runtime.run, "05_draft")
    assert newer.manifest.generation == 2
    assert newer.manifest.pending_stage == "05_draft"
    assert not (runtime.run / "report.md").exists()
    assert (runtime.run / "history/exports-before-2/report.md").read_bytes() == old_report
    assert any((runtime.run / "history").glob("*/05_draft/draft.md"))
    assert "Prefer shorter explanations" in (
        runtime.run / "factory/2/0-05_draft.json"
    ).read_text()
    newer.execute(resume=True, auto_approve=True)
    assert newer.manifest.status == "complete"
    assert (replay(workspace, newer.run).run / "report.md").read_bytes() == (
        newer.run / "report.md"
    ).read_bytes()


def test_edited_approved_upstream_file_requires_rerun(new_run):
    runtime = new_run()
    runtime.execute()
    runtime.execute(resume=True)
    plan = runtime.run / "01_scope/plan.json"
    payload = read_json(plan)
    payload["question"] = "Changed after approval"
    write_json(plan, payload)
    with pytest.raises(PipelineError, match="Approved files"):
        runtime.check_upstream("02_discover")


def test_replay_requires_every_recording_and_never_falls_back(new_run, workspace):
    runtime = new_run()
    runtime.execute(auto_approve=True)
    next((runtime.run / "recordings").glob("*.json")).unlink()
    with pytest.raises(PipelineError, match="cache miss"):
        replay(workspace, runtime.run)


def test_replay_uses_frozen_contracts_after_workspace_changes(new_run, workspace):
    runtime = new_run()
    runtime.execute(auto_approve=True)
    (workspace / "IDENTITY.md").write_text("A completely different instruction")
    copy = replay(workspace, runtime.run)
    assert (copy.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_exhausted_model_budget_is_saved_and_rerun_can_raise_limit(new_run, workspace):
    settings = Settings()
    settings.limits.model_requests = 1
    runtime = new_run(settings=settings)
    with pytest.raises(PipelineError, match="limit is exhausted"):
        runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "failed"
    assert runtime.manifest.usage.model_requests == 1
    recovered = rerun(workspace, runtime.run, "04_evidence", True, max_model_calls=16)
    assert recovered.manifest.status == "complete"


def test_one_followup_round_is_bounded_and_replay_matches(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"
    path = runtime.run / "04_evidence/evidence.json"
    evidence = read_json(path)
    evidence["followup_queries"] = ["one targeted follow-up"]
    write_json(path, evidence)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "02_discover"
    # The follow-up search is numbered F1, and the source it finds is traced to it.
    follow_ups = read_json(runtime.run / "02_discover/sources.json")["follow_ups"]
    assert follow_ups == [{"id": "F1", "question": "one targeted follow-up", "raised_in_round": 0}]
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert runtime.manifest.round == 1
    assert runtime.manifest.usage.search_requests == 3
    assert len(runtime.manifest.reviews) == 9
    groups = read_json(runtime.run / "04_evidence/passages.json")["sources"]
    found = [group["source_id"] for group in groups if group["found_for"] == ["F1"]]
    assert len(found) == 1
    items = read_json(runtime.run / "04_evidence/evidence.json")["items"]
    answers = [item["id"] for item in items if item["answers"] == ["F1"]]
    assert answers and all(item["source_id"] in found for item in items if item["id"] in answers)
    # The report says where F1 is answered, and nothing marks it as open.
    report = (runtime.run / "report.md").read_text()
    assert "## Follow-up questions" in report and "- ◆ **F1**: one targeted follow-up" in report
    # Each answer is named with its title, which says what the quote shows.
    assert all(item["title"] for item in items)
    labels = "; ".join(f"{item['id']} — {item['title']}" for item in items if item["id"] in answers)
    assert f"Answered by {labels}. Cited in Supporting analysis" in report
    assert all(f"[{eid}]" in report for eid in answers)
    assert "Found for follow-up ◆ F1" in report and "Answers follow-up ◆ F1." in report
    trace = read_json(runtime.run / "traceability.json")
    assert trace["follow_ups"][0]["cited_evidence_ids"] == answers
    assert all(claim["follow_ups"] == ["F1"] for claim in trace["claims"]
               if set(claim["evidence_ids"]) & set(answers))
    limitations = read_json(runtime.run / "06_verify/audit.json")["limitations"]
    assert not any(line.startswith("Follow-up question") for line in limitations)
    copied = replay(workspace, runtime.run)
    assert copied.manifest.round == 1
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_search_budget_omissions_survive_replay(new_run, workspace):
    settings = Settings()
    settings.limits.search_requests = 1
    runtime = new_run(settings=settings)
    runtime.execute(auto_approve=True)
    assert runtime.manifest.usage.search_requests == 1
    inventory = read_json(runtime.run / "02_discover/sources.json")
    assert inventory["notes"]
    copied = replay(workspace, runtime.run)
    assert read_json(copied.run / "02_discover/sources.json") == inventory


def test_local_markdown_is_copied_and_failure_is_visible(new_run, tmp_path):
    document = tmp_path / "empty.md"
    document.write_text("")
    runtime = new_run(inputs=[document])
    document.write_text("Modified after input snapshot")
    runtime.execute(auto_approve=True)
    inventory = read_json(runtime.run / "03_read/sources.json")
    failed = [source for source in inventory["sources"] if source["kind"] == "local"][0]
    assert failed["status"] == "unsupported"
    assert "No extractable text" in failed["note"]
    assert "No extractable text" in (runtime.run / "report.md").read_text()


def test_forged_excerpt_is_rejected_at_review(new_run):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    data = read_json(path)
    data["items"][0]["excerpt"] = "This text does not occur in the source."
    write_json(path, data)
    with pytest.raises(PipelineError, match="excerpt does not match"):
        runtime.validate("04_evidence")


def test_no_usable_sources_blocks_evidence_even_in_automatic_mode(new_run):
    runtime = new_run()
    runtime.execute()
    runtime.execute(resume=True)
    path = runtime.run / "02_discover/sources.json"
    data = read_json(path)
    data["sources"] = []
    write_json(path, data)
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "awaiting_review"
    assert runtime.manifest.pending_stage == "03_read"
    assert not (runtime.run / "04_evidence/evidence.json").exists()
    assert not (runtime.run / "report.md").exists()
    with pytest.raises(PipelineError, match="No usable source text"):
        runtime.execute(resume=True)


def test_recorded_failures_and_integrity_are_enforced(new_run, workspace):
    runtime = new_run()
    runtime.execute(auto_approve=True)
    path = next((runtime.run / "recordings").glob("*.json"))
    payload = json.loads(path.read_text())
    payload["response"]["data"]["tampered"] = True
    write_json(path, payload)
    with pytest.raises(PipelineError, match="integrity"):
        replay(workspace, runtime.run)
