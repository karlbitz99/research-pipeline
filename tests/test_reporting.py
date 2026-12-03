"""Default report contract: real graph, bounded responses, reviewed files, no APIs."""

import json

import pytest

from research_pipeline.compat import (
    V2_HASH,
    V3_HASH,
    V4_HASH,
    freeze_legacy_contracts,
    legacy_module,
)
from research_pipeline.engine import Runtime, derive_run, replay, rerun
from research_pipeline.models import (
    Documents,
    EvidenceItem,
    EvidenceSelection,
    EvidenceSelections,
    EvidenceSet,
    Passage,
    Passages,
    ReportComposition,
)
from research_pipeline.reporting import (
    composition_issues,
    passages_for,
    report_issues,
    selection_issues,
)
from research_pipeline.storage import PipelineError, read_json, read_record, write_json


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_every_new_run_gets_structure_and_code_owned_source_trail(new_run, workspace, topic):
    runtime = new_run(topic)
    runtime.execute(auto_approve=True)
    manifest = runtime.manifest
    assert manifest.schema_version == 5 and manifest.report_format == "structured-v1"
    assert manifest.usage.model_requests == 4 and manifest.usage.external_requests == 0
    report = (runtime.run / "report.md").read_text()
    evidence = read_record(runtime.run / "04_evidence/evidence.json", EvidenceSet)
    documents = read_record(runtime.run / "03_read/documents.json", Documents)
    assert report_issues(report, evidence, documents) == []
    for heading in ("Main claim", "Supporting analysis", "Conclusion", "References", "Evidence trail"):
        assert f"\n## {heading}\n\n" in report
    assert not (runtime.run / "report.reviewed.md").exists()
    trace = read_json(runtime.run / "traceability.json")
    assert trace["claims"] and trace["sources"] and trace["evidence"]
    assert {c["section"] for c in trace["claims"]} >= {"Main claim", "Supporting analysis", "Conclusion"}
    assert set(trace["citations"]) == {e.id for e in evidence.items}
    for entry in trace["evidence"]:
        assert entry["source"]["id"] == entry["source_id"]
        assert entry["source"]["location"] in report
        assert entry["source"]["retrieved_at"] in report
        assert (runtime.run / entry["source_path"]).exists()
    copied = replay(workspace, runtime.run)
    assert (copied.run / "traceability.json").read_bytes() == (runtime.run / "traceability.json").read_bytes()


def test_passages_are_bounded_exact_source_slices_with_stable_identifiers():
    source = {"id": "S0123456789ab", "title": "PDF", "kind": "web", "location": "https://example.org/a.pdf"}
    text = "An exact sentence with punctuation. " * 47 + "LongToken" * 100
    documents = Documents.model_validate({"documents": [{"source": source,
        "segments": [{"id": "p12-b3", "text": text}]}]})
    passages = passages_for(documents)
    assert passages == passages_for(documents)
    for passage in passages.passages:
        assert 0 < len(passage.text) <= 600
        assert text[passage.start:passage.end] == passage.text
        assert passage.segment_id == "p12-b3"
    assert "".join(p.text.replace(" ", "") for p in passages.passages) == text.replace(" ", "")


@pytest.mark.parametrize("stage,field,bad", [
    ("04_evidence", "new_items", "Punknown"),
    ("05_draft", "main_claim", "E999"),
])
def test_invalid_references_receive_one_bounded_feedback_retry(new_run, workspace, stage, field, bad):
    runtime = new_run()
    fixture = runtime.recorder.client
    original_model = fixture.model
    attempts = []

    def response(request):
        result = original_model(request)
        if request["stage"] == stage:
            attempts.append(request)
            if len(attempts) == 1:
                data = json.loads(result["content"])
                if stage == "04_evidence":
                    data[field][0]["passage_id"] = bad
                else:
                    data[field]["evidence_ids"] = [bad]
                result["content"] = json.dumps(data)
        return result

    fixture.model = response
    runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert len(attempts) == 2 and attempts[1]["attempt"] == 1
    assert "Validation errors" in attempts[1]["messages"][-1]["content"]
    assert runtime.manifest.usage.model_requests == 5
    if stage == "04_evidence":
        envelope = json.loads(attempts[0]["messages"][1]["content"])["artifacts"]
        assert "03_read/documents.json" not in envelope
        assert "04_evidence/passages.json" in envelope
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_invalid_passages_stop_after_two_attempts_without_a_fake_handoff(new_run):
    runtime = new_run()
    original = runtime.recorder.client.model

    def bad(request):
        response = original(request)
        if request["stage"] == "04_evidence":
            result = json.loads(response["content"])
            result["new_items"][0]["passage_id"] = "Punknown"
            response["content"] = json.dumps(result)
        return response

    runtime.recorder.client.model = bad
    with pytest.raises(PipelineError, match="two attempts.*Unknown passage"):
        runtime.execute(auto_approve=True)
    assert runtime.manifest.usage.model_requests == 3
    assert not (runtime.run / "04_evidence/evidence.json").exists()


def test_reviewed_narrative_is_preserved_and_generated_references_are_rebuilt(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    for _ in range(4):
        runtime.execute(resume=True)
    path = runtime.run / "05_draft/draft.md"
    markdown = path.read_text().replace("## Main claim\n\n", "## Main claim\n\nA reviewer adds this qualification. ")
    markdown = markdown.replace("## References\n\n", "## References\n\nInvented bibliography entry.\n\n")
    path.write_text(markdown)
    runtime = Runtime(workspace, runtime.run)
    runtime.execute(resume=True, auto_approve=True)
    report = (runtime.run / "report.md").read_text()
    assert "A reviewer adds this qualification." in report
    assert "Invented bibliography entry." not in report
    assert runtime.manifest.usage.model_requests == 4
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


@pytest.mark.parametrize("damage", ["heading", "uncited", "unknown"])
def test_structural_or_citation_damage_blocks_draft_approval(new_run, damage):
    runtime = new_run()
    runtime.execute()
    for _ in range(4):
        runtime.execute(resume=True)
    path = runtime.run / "05_draft/draft.md"
    text = path.read_text()
    if damage == "heading":
        text = text.replace("## Conclusion", "## Other section")
    elif damage == "uncited":
        text = text.replace("## Conclusion\n\n", "## Conclusion\n\nUncited factual assertion.\n\n")
    else:
        text = text.replace("[E1]", "[E999]")
    path.write_text(text)
    before = runtime.manifest.usage.model_requests
    with pytest.raises(PipelineError, match="Report checks failed"):
        runtime.validate("05_draft")
    assert runtime.manifest.usage.model_requests == before


def test_followup_retains_approved_records_and_identifiers_automatically(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    prior = read_json(path)
    prior["items"][0]["claim"] = "A reviewer narrowed this claim before follow-up."
    prior["followup_queries"] = ["One targeted follow-up query"]
    write_json(path, prior)
    runtime.execute(resume=True)
    runtime.execute(resume=True)
    runtime.review_coverage("continue_limited", "Synthetic sources do not supply additional origins.")
    runtime = Runtime(workspace, runtime.run)
    runtime.execute(resume=True)
    current = read_json(path)
    assert current["items"] == prior["items"]
    assert current["followup_queries"] == []
    assert read_json(runtime.run / "04_evidence/previous_evidence.json")["items"] == prior["items"]
    runtime.execute(resume=True, auto_approve=True)
    assert prior["items"][0]["claim"] in (runtime.run / "report.md").read_text()
    assert (replay(workspace, runtime.run).run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_saved_v2_runtime_is_pinned_and_new_copy_uses_structured_defaults(workspace):
    old = legacy_module("v2")
    from research_pipeline.legacy.v2.models import ResearchBrief, Settings
    fixture = read_json(workspace / "fixtures/architecture.json")
    path = old.make_run(workspace, ResearchBrief(question=fixture["question"]), "demo", Settings(), fixture="architecture")
    freeze_legacy_contracts(path, 1, "v2")
    runtime = Runtime(workspace, path)
    runtime.execute()
    assert runtime.manifest.implementation_sha256 == V2_HASH
    assert "report_format" not in runtime.manifest.model_dump()
    runtime = Runtime(workspace, path)
    runtime.execute(resume=True, auto_approve=True)
    original = (path / "report.md").read_bytes()
    copied = replay(workspace, path)
    assert (copied.run / "report.md").read_bytes() == original
    from research_pipeline.models import Settings as CurrentSettings
    fresh = derive_run(workspace, path, CurrentSettings())
    upgraded = Runtime(workspace, fresh)
    assert upgraded.manifest.report_format == "structured-v1"
    upgraded.execute(auto_approve=True)
    assert "## Main claim" in (fresh / "report.md").read_text()
    assert (path / "report.md").read_bytes() == original
    assert old.implementation_hash() == V2_HASH


@pytest.mark.parametrize("version, schema, expected", [("v3", 3, V3_HASH), ("v4", 4, V4_HASH)])
def test_saved_runtime_is_pinned_across_resume_rerun_and_replay(workspace, version, schema, expected):
    import importlib
    old = legacy_module(version)
    models = importlib.import_module(f"research_pipeline.legacy.{version}.models")
    ResearchBrief, Settings = models.ResearchBrief, models.Settings
    fixture = read_json(workspace / "fixtures/architecture.json")
    path = old.make_run(workspace, ResearchBrief(question=fixture["question"]), "demo", Settings(),
                        fixture="architecture")
    # Current contracts must not leak into stages the old run has not attempted yet.
    contract = workspace / "stages/04_evidence/CONTEXT.md"
    contract.write_text(contract.read_text() + "\nA later contract edit.\n")
    Runtime(workspace, path).execute()
    runtime = Runtime(workspace, path)
    assert runtime.manifest.implementation_sha256 == expected
    runtime.execute(resume=True, auto_approve=True)
    assert "A later contract edit." not in read_json(path / "factory/1/0-04_evidence.json")["contract"]
    original = (path / "report.md").read_bytes()
    assert (replay(workspace, path).run / "report.md").read_bytes() == original
    assert rerun(workspace, path, "05_draft", auto_approve=True).manifest.generation == 2
    assert read_json(path / "manifest.json")["schema_version"] == schema
    assert old.implementation_hash() == expected


def test_empty_evidence_produces_an_explicit_unanswered_report(new_run):
    runtime = new_run()
    runtime.recorder.client.fixture["facts"] = []
    runtime.execute(auto_approve=True)
    report = (runtime.run / "report.md").read_text()
    assert "No supported answer could be established" in report
    assert "research question remains unanswered" in report
    assert read_json(runtime.run / "traceability.json")["citations"] == []
    assert runtime.manifest.usage.model_requests == 3
    assert runtime.manifest.status == "complete"


def test_evidence_and_draft_must_use_every_reviewer_pick():
    passages = Passages(passages=[
        Passage(id=f"P{n}", source_id=source, segment_id="p1-b1", start=0, end=4, text="text")
        for n, source in enumerate(["Sa", "Sa", "Sb"], 1)])

    def chosen(*ids):
        return EvidenceSelections(new_items=[
            EvidenceSelection(passage_id=pid, claim="A claim.", kind="supported", explanation="")
            for pid in ids], gaps=[], followup_queries=[])

    assert selection_issues(chosen("P1", "P2"), passages, ["Sa"], 7) == []
    assert selection_issues(chosen("P1", "P2"), passages, ["Sb"], 7) == [
        "The reviewer picked these sources; select at least one passage from each: Sb"]
    assert selection_issues(chosen("P1", "P2", "P3"), passages, ["Sb"], 2) == [
        "Select at most 2 passages."]
    evidence = EvidenceSet(gaps=[], items=[
        EvidenceItem(id=f"E{n}", claim="A claim.", source_id=source, segment_id="p1-b1",
                     excerpt="text")
        for n, source in enumerate(["Sa", "Sb", "Sb"], 1)])
    paragraph = {"text": "Plain prose.", "evidence_ids": ["E1"]}
    composition = ReportComposition(
        title="Title", main_claim=paragraph, conclusion=paragraph, disagreements=[],
        supporting_paragraphs=[paragraph | {"heading": "Point"}], limitations=[])
    assert composition_issues(composition, evidence, ["Sa"]) == []
    assert composition_issues(composition, evidence, ["Sb"]) == [
        "The reviewer picked Sb; cite at least one of E2, E3."]
