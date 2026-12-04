"""Evidence and Draft replies get more output tokens for each research question beyond three."""

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from research_pipeline.cli import app
from research_pipeline.compat import legacy_module
from research_pipeline.engine import Runtime, checked_settings, replay, rerun
from research_pipeline.models import Limits, Settings, output_token_budget
from research_pipeline.storage import PipelineError, read_json, write_json


def reply_budgets(run):
    """The max_tokens each saved model request sent, by stage, in the order they were sent."""
    sent = {}
    for path in sorted((run / "recordings").glob("*.json"), key=lambda p: p.stat().st_mtime_ns):
        record = read_json(path)
        if record["kind"] == "model" and record["request"]["attempt"] == 0:
            sent.setdefault(record["request"]["stage"], []).append(record["request"]["max_tokens"])
    return sent


def settings(max_output_tokens=3000, **limits):
    return Settings(limits=Limits(max_output_tokens=max_output_tokens, **limits))


def add_subquestions(runtime, count):
    """Edit the Scope handoff before approving it, as a reviewer would."""
    path = runtime.run / "01_scope/plan.json"
    plan = read_json(path)
    plan["subquestions"] += [f"An added subquestion {n + 1}?" for n in range(count)]
    write_json(path, plan)


@pytest.mark.parametrize("stage, questions, expected", [
    ("04_evidence", 1, 4000), ("04_evidence", 3, 4000), ("04_evidence", 4, 5334),
    ("05_draft", 5, 6667), ("05_draft", 6, 8000),
    # Scope writes the questions and Verify reviews the draft as a whole: neither grows.
    ("01_scope", 5, 4000), ("06_verify", 5, 4000),
])
def test_each_question_beyond_three_adds_a_third_at_evidence_and_draft(stage, questions, expected):
    assert output_token_budget(Limits(max_output_tokens=4000), stage, questions) == expected


def test_the_ceiling_caps_the_scaled_budget_and_cannot_sit_below_it():
    assert output_token_budget(Limits(max_output_tokens=6000), "05_draft", 5) == 8000
    roomy = Limits(max_output_tokens=6000, output_token_ceiling=12000)
    assert output_token_budget(roomy, "05_draft", 5) == 10000
    # A ceiling equal to the per-reply budget turns the growth off.
    fixed = Limits(max_output_tokens=4000, output_token_ceiling=4000)
    assert output_token_budget(fixed, "05_draft", 9) == 4000
    with pytest.raises(ValidationError, match="ceiling cannot be lower"):
        Limits(max_output_tokens=6000, output_token_ceiling=4000)
    with pytest.raises(PipelineError, match="^Invalid limits: The output-token ceiling"):
        checked_settings({"limits": {"max_output_tokens": 6000, "output_token_ceiling": 4000}})


def test_added_subquestions_raise_evidence_and_draft_budgets_only(new_run, workspace):
    runtime = new_run(settings=settings(3000))
    runtime.execute()
    add_subquestions(runtime, 2)  # Five research questions.
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert reply_budgets(runtime.run) == {"01_scope": [3000], "04_evidence": [5000],
                                          "05_draft": [5000], "06_verify": [3000]}
    assert runtime.manifest.settings.limits.max_output_tokens == 3000  # The setting is unchanged.
    # Replay counts the same approved questions, so every saved request matches.
    copied = replay(workspace, runtime.run)
    assert copied.manifest.usage.model_requests == 0
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_follow_up_questions_count_from_the_round_that_numbers_them(new_run, workspace):
    runtime = new_run(settings=settings(3000))
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    write_json(path, read_json(path) | {"followup_queries": ["First follow-up", "Second follow-up"]})
    runtime.execute(resume=True)
    assert [item["id"] for item in read_json(runtime.run / "02_discover/sources.json")["follow_ups"]] == [
        "F1", "F2"]
    runtime.execute(resume=True)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"
    assert runtime.research_questions() == 5 and runtime.reply_budget("05_draft") == 5000
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    # Three subquestions before the follow-up; three plus F1 and F2 after it.
    assert reply_budgets(runtime.run)["04_evidence"] == [3000, 5000]
    assert reply_budgets(runtime.run)["05_draft"] == [5000]
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_a_rerun_can_raise_the_ceiling_and_keeps_the_old_settings(new_run, workspace):
    runtime = new_run(settings=settings(6000))
    runtime.execute()
    add_subquestions(runtime, 2)
    runtime.execute(resume=True, auto_approve=True)
    assert reply_budgets(runtime.run)["05_draft"] == [8000]  # 10,000 capped by the default.
    with pytest.raises(PipelineError, match="ceiling cannot be lower"):
        rerun(workspace, runtime.run, "05_draft", output_token_ceiling=5000)
    raised = rerun(workspace, runtime.run, "05_draft", True, output_token_ceiling=12000)
    assert raised.manifest.status == "complete"
    assert reply_budgets(runtime.run)["05_draft"] == [8000, 10000]
    before = read_json(runtime.run / "history/settings-before-2/manifest.json")
    assert before["settings"]["limits"]["output_token_ceiling"] == 8000


def test_a_saved_runtime_keeps_one_budget_and_refuses_a_ceiling(workspace):
    import importlib
    old = legacy_module("v6")
    models = importlib.import_module("research_pipeline.legacy.v6.models")
    question = read_json(workspace / "fixtures/architecture.json")["question"]
    path = old.make_run(workspace, models.ResearchBrief(question=question), "demo", models.Settings(),
                        fixture="architecture")
    Runtime(workspace, path).execute(auto_approve=True)
    with pytest.raises(PipelineError, match="saved runtime"):
        rerun(workspace, path, "05_draft", output_token_ceiling=12000)
    assert "output_token_ceiling" not in read_json(path / "manifest.json")["settings"]["limits"]
    # Raising the one budget still works, as it did for this runtime.
    assert rerun(workspace, path, "05_draft", True, max_output_tokens=6000).manifest.status == "complete"
    assert set(reply_budgets(path)["05_draft"]) == {2000, 6000}


def test_the_cli_shows_the_reply_budget_and_explains_a_bad_ceiling(new_run, workspace, monkeypatch):
    monkeypatch.setenv("RESEARCH_WORKSPACE", str(workspace))
    runtime = new_run(settings=settings(3000))
    runtime.execute()
    add_subquestions(runtime, 1)
    for _ in range(4):
        runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "05_draft"
    cli = CliRunner()
    shown = cli.invoke(app, ["review", runtime.manifest.run_id])
    assert shown.exit_code == 0
    assert "Reply budget: 4,000 output tokens for 4 research questions (3,000 covers 3; ceiling 8,000)." \
        in shown.output
    refused = cli.invoke(app, ["rerun", runtime.manifest.run_id, "--from", "05",
                               "--max-output-tokens", "6000", "--output-token-ceiling", "5000"])
    assert refused.exit_code == 1
    assert "ceiling cannot be lower than the output tokens per reply" in refused.output
