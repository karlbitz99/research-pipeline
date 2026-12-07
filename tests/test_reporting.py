"""Default report contract: real graph, bounded responses, reviewed files, no APIs."""

import json

import pytest

from research_pipeline.compat import (
    V2_HASH,
    V3_HASH,
    V4_HASH,
    V5_HASH,
    V6_HASH,
    V7_HASH,
    V8_HASH,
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
    FollowUp,
    Passage,
    Passages,
    ReportComposition,
    Source,
    SourceInventory,
)
from research_pipeline.reporting import (
    NON_ANSWER,
    answer_issues,
    binding_picks,
    composition_issues,
    evidence_title_issues,
    non_answer_issues,
    passages_for,
    pick_issues,
    provenance,
    report_issues,
    resolve_selections,
    selection_issues,
)
from research_pipeline.storage import PipelineError, read_json, read_record, write_json


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_every_new_run_gets_structure_and_code_owned_source_trail(new_run, workspace, topic):
    runtime = new_run(topic)
    runtime.execute(auto_approve=True)
    manifest = runtime.manifest
    assert manifest.schema_version == 9 and manifest.report_format == "structured-v1"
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
    prior["items"][1]["title"] = "A reviewer's own title, kept through the follow-up"
    prior["followup_queries"] = ["One targeted follow-up query"]
    write_json(path, prior)
    runtime.execute(resume=True)
    runtime.execute(resume=True)
    runtime.review_coverage("continue_limited", "Synthetic sources do not supply additional origins.")
    runtime = Runtime(workspace, runtime.run)
    runtime.execute(resume=True)
    current = read_json(path)
    # Approved records stay as they were; the follow-up source adds records that answer F1.
    assert current["items"][:len(prior["items"])] == prior["items"]
    assert [item["answers"] for item in current["items"][len(prior["items"]):]] == [["F1"], ["F1"]]
    assert all(item["title"] for item in current["items"][len(prior["items"]):])
    assert current["followup_queries"] == []
    assert read_json(runtime.run / "04_evidence/previous_evidence.json")["items"] == prior["items"]
    runtime.execute(resume=True, auto_approve=True)
    assert prior["items"][0]["claim"] in (runtime.run / "report.md").read_text()
    # A title approved before the follow-up keeps its approved wording in the report.
    assert "### E2 — A reviewer's own title, kept through the follow-up\n" in (
        runtime.run / "report.md").read_text()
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


@pytest.mark.parametrize("version, schema, expected", [("v3", 3, V3_HASH), ("v4", 4, V4_HASH),
                                                       ("v5", 5, V5_HASH), ("v6", 6, V6_HASH),
                                                       ("v7", 7, V7_HASH), ("v8", 8, V8_HASH)])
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
            EvidenceSelection(passage_id=pid, title="What it shows", claim="A claim.",
                              kind="supported", explanation="")
            for pid in ids], gaps=[], followup_queries=[])

    assert selection_issues(chosen("P1", "P2"), passages, ["Sa"], 7) == []
    assert selection_issues(chosen("P1", "P2"), passages, ["Sb"], 7) == [
        "The reviewer picked these sources; select at least one passage from each: Sb. If none of "
        "a pick's passages bears on the question, list it in unusable_picks with the reason instead."]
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


def test_follow_up_answers_are_checked_and_the_draft_must_cite_them():
    passages = Passages(passages=[
        Passage(id="P1", source_id="Sa", segment_id="p1-b1", start=0, end=4, text="text")])
    selection = EvidenceSelections(new_items=[EvidenceSelection(
        passage_id="P1", title="What it shows", claim="A claim.", kind="supported",
        explanation="", answers=["F2"])],
        gaps=[], followup_queries=[])
    assert selection_issues(selection, passages, follow_ups=["F1", "F2"]) == []
    assert selection_issues(selection, passages, follow_ups=["F1"]) == [
        "Unknown follow-up question in answers: F2. Use only F1, or []."]
    assert selection_issues(selection, passages) == [
        "Unknown follow-up question in answers: F2. No follow-up question is open: leave answers empty."]
    evidence = EvidenceSet(gaps=[], items=[
        EvidenceItem(id="E1", claim="A claim.", source_id="Sa", segment_id="p1-b1", excerpt="text"),
        EvidenceItem(id="E2", claim="A claim.", source_id="Sa", segment_id="p1-b1", excerpt="text",
                     answers=["F1"])])
    asked = [FollowUp(id="F1", question="Why?", raised_in_round=0)]
    assert answer_issues(evidence, asked) == []
    assert answer_issues(evidence, []) == [
        "E2 answers unknown follow-up question F1. Use one of: none (no follow-up search has run)."]
    paragraph = {"text": "Plain prose.", "evidence_ids": ["E1"]}
    composition = ReportComposition(
        title="Title", main_claim=paragraph, conclusion=paragraph, disagreements=[],
        supporting_paragraphs=[paragraph | {"heading": "Point"}], limitations=[])
    assert composition_issues(composition, evidence, follow_ups=["F1"]) == [
        "Follow-up question F1 has approved answers; cite at least one of E2."]
    composition.conclusion.evidence_ids = ["E1", "E2"]
    assert composition_issues(composition, evidence, follow_ups=["F1"]) == []


@pytest.mark.parametrize("claim", [
    "No relevant information on Gulag mortality or labor conditions found in CIA document collection.",
    "Nothing directly relevant to the question appears here.",
    "The passage does not address mortality among office workers.",
    "This source doesn't mention age or weight.",
    "The page is not relevant to the question.",
])
def test_a_claim_that_the_passage_has_nothing_relevant_is_a_non_answer(claim):
    assert NON_ANSWER.search(claim)


@pytest.mark.parametrize("claim", [
    "Soviet medical statistics did not include births earlier than 28 weeks.",
    "Prisoners received no medical care in the northern camps.",
    "No records of the transfers survived the war.",
    "Prior office work was not relevant to survival in the camps.",
    "The 1953 decree does not mention political prisoners.",
])
def test_a_finding_that_something_is_absent_is_still_evidence(claim):
    assert not NON_ANSWER.search(claim)


def test_evidence_may_list_a_named_pick_as_unusable_with_a_reason():
    passages = Passages(passages=[
        Passage(id=f"P{n}", source_id=source, segment_id="p1-b1", start=0, end=4, text="text")
        for n, source in enumerate(["Sa", "Sb"], 1)])

    def reply(ids, unusable):
        return EvidenceSelections.model_validate({"new_items": [
            {"passage_id": pid, "title": "What it shows", "claim": "A claim.", "kind": "supported",
             "explanation": ""}
            for pid in ids], "gaps": [], "followup_queries": [],
            "unusable_picks": [{"source_id": sid, "reason": why} for sid, why in unusable]})

    assert selection_issues(reply(["P1"], [("Sb", "Only links.")]), passages, ["Sb"], 7) == []
    assert selection_issues(reply(["P1"], [("Sa", "Only links.")]), passages, ["Sb"], 7) == [
        "List in unusable_picks only the reviewer picks the task names, not: Sa",
        "The reviewer picked these sources; select at least one passage from each: Sb. If none of "
        "a pick's passages bears on the question, list it in unusable_picks with the reason instead."]
    assert selection_issues(reply(["P2"], [("Sb", "Only links.")]), passages, ["Sb"], 7) == [
        "Quote a reviewer pick or list it in unusable_picks, not both: Sb"]
    assert selection_issues(reply(["P1"], [("Sb", "  ")]), passages, ["Sb"], 7) == [
        "Give the reason for each source in unusable_picks."]
    previous = EvidenceSet(items=[], gaps=[], released_picks=[{"source_id": "Sc", "reason": "Old."}])
    evidence = resolve_selections(reply(["P1"], [("Sb", " Only links. ")]), passages, previous)
    assert [item.model_dump() for item in evidence.released_picks] == [
        {"source_id": "Sc", "reason": "Old.", "by": "reviewer"},
        {"source_id": "Sb", "reason": "Only links.", "by": "model"}]


def test_a_pick_binds_unless_read_found_it_off_topic_or_a_review_released_it():
    def source(letter, **fields):
        return Source(**{"id": "S" + letter * 12, "title": letter, "kind": "web", "status": "read",
                         "location": f"https://{letter}.org/", "reviewer_pick": True} | fields)

    inventory = SourceInventory(queries=[], sources=[
        source("a"), source("b", quality="off_topic"), source("c", status="unavailable"),
        source("d", quality="thin"), source("e", reviewer_pick=False)])
    evidence = EvidenceSet(gaps=[], items=[EvidenceItem(
        id="E1", claim="A claim.", source_id="S" + "a" * 12, segment_id="p1-b1", excerpt="x")])
    assert [s.title for s in binding_picks(inventory)] == ["a", "d"]
    assert pick_issues(evidence, inventory) == [
        f"Reviewer pick d (S{'d' * 12}) has no quote. Add one, or release it in released_picks "
        "with the reason it has nothing usable."]
    evidence = EvidenceSet.model_validate(evidence.model_dump() | {
        "released_picks": [{"source_id": "S" + "d" * 12, "reason": "A cookie notice."}]})
    assert [s.title for s in binding_picks(inventory, evidence)] == ["a"]
    assert pick_issues(evidence, inventory) == []


def test_a_draft_retry_restates_that_citations_go_only_in_evidence_ids(new_run, monkeypatch):
    from research_pipeline.adapters import FixtureClient
    from research_pipeline.engine import DRAFT_RETRY_HINT

    original, retries = FixtureClient.model, []

    def cites_in_prose_once(client, request):
        result = original(client, request)
        if request["stage"] == "05_draft" and request["attempt"] == 0:
            composition = json.loads(result["content"])
            composition["main_claim"]["text"] += " [E1]"
            result = result | {"content": json.dumps(composition)}
        elif request["stage"] == "05_draft":
            retries.append(request["messages"][-1]["content"])
        return result

    monkeypatch.setattr(FixtureClient, "model", cites_in_prose_once)
    runtime = new_run()
    runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "complete"
    [retry] = retries
    assert "Return plain prose; put citations only in evidence_ids." in retry
    assert retry.endswith(DRAFT_RETRY_HINT) and "only in evidence_ids" in DRAFT_RETRY_HINT


def test_the_report_traces_each_follow_up_or_says_it_is_still_open():
    found = Source(id="S" + "a" * 12, title="Found for F1", kind="web", location="https://a.org/x",
                   status="read", discovery_queries=["first planned query", "Why did it change?"])
    other = Source(id="S" + "b" * 12, title="Planned", kind="web", location="https://b.org/y",
                   status="read", discovery_queries=["first planned query"])
    inventory = SourceInventory(sources=[found, other], queries=[], follow_ups=[
        FollowUp(id="F1", question="Why did it change?", raised_in_round=0),
        FollowUp(id="F2", question="Who noticed?", raised_in_round=0)])
    evidence = EvidenceSet(gaps=[], items=[
        EvidenceItem(id="E1", claim="Planned claim.", source_id=other.id, segment_id="p1-b1",
                     excerpt="text"),
        EvidenceItem(id="E2", claim="It changed because of X.", source_id=found.id,
                     segment_id="p1-b1", excerpt="text", answers=["F1"])])
    body = ("# Title\n\n## Main claim\n\nA claim. [E1]\n\n## Supporting analysis\n\n### Why\n\n"
            "It changed. [E2]\n\n## Disagreements\n\nNone. [E1]\n\n"
            "## Limitations and open questions\n\n- Gap\n\n## Conclusion\n\nDone. [E1]\n")
    markdown, data = provenance(body, evidence, inventory)
    assert ("- ◆ **F1**: Why did it change? Sources found for it and read: Saaaaaaaaaaaa. "
            "Answered by E2. Cited in Supporting analysis › Why.") in markdown
    assert ("- ▲ **F2**: Who noticed? No source found for it could be read. "
            "No approved quote answers it, so it remains open.") in markdown
    assert "Found for follow-up ◆ F1. Retrieved" in markdown
    assert "Answers follow-up ◆ F1." in markdown
    assert markdown.index("## Follow-up questions") < markdown.index("## References")
    # Follow-up lines name evidence without brackets, so they don't count as citations.
    assert data["citations"] == ["E1", "E2"]
    assert [claim["follow_ups"] for claim in data["claims"]] == [[], ["F1"], [], []]
    assert data["follow_ups"][0]["places"] == ["Supporting analysis › Why"]
    assert data["follow_ups"][1]["evidence_ids"] == []
    # An answer that the narrative stops citing is reported as such.
    markdown, _ = provenance(body.replace("[E2]", "[E1]"), evidence, inventory)
    assert "Its approved answers are not cited here: E2." in markdown


def test_unknown_follow_up_answers_block_evidence_approval(new_run):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    evidence = read_json(path)
    evidence["items"][0]["answers"] = ["F1"]
    write_json(path, evidence)
    with pytest.raises(PipelineError, match="answers unknown follow-up question F1"):
        runtime.validate("04_evidence")


def test_a_follow_up_with_no_answer_is_listed_as_open(new_run):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    write_json(path, read_json(path) | {"followup_queries": ["A question no source answers"]})
    runtime.recorder.client.fixture["follow_up_facts"] = []
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    limitations = read_json(runtime.run / "06_verify/audit.json")["limitations"]
    assert "Follow-up question F1 has no approved answer: A question no source answers" in limitations
    report = (runtime.run / "report.md").read_text()
    assert "- ◆ **F1**: A question no source answers" in report
    assert "No approved quote answers it, so it remains open." in report


@pytest.mark.parametrize("topic", ["architecture", "urban-trees"])
def test_each_record_gets_a_plain_english_title_shown_with_its_id(new_run, workspace, topic):
    runtime = new_run(topic)
    runtime.execute(auto_approve=True)
    fixture = read_json(workspace / "fixtures" / f"{topic}.json")
    evidence = read_record(runtime.run / "04_evidence/evidence.json", EvidenceSet)
    assert [item.title for item in evidence.items] == [fact["title"] for fact in fixture["facts"]]
    view = (runtime.run / "04_evidence/evidence.md").read_text()
    report = (runtime.run / "report.md").read_text()
    for item in evidence.items:
        # The view keeps the bare ID as its heading, so links to evidence.md#e1 still land.
        assert (f"## {item.id}\n\nTitle (a summary of what the quote shows, not a quote): "
                f"{item.title}\n") in view
        assert f"### {item.id} — {item.title}\n" in report
    assert "approved at Evidence review; it is not a quotation." in report
    trace = read_json(runtime.run / "traceability.json")
    assert {entry["id"]: entry["title"] for entry in trace["evidence"]} == {
        item.id: item.title for item in evidence.items}
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


QUOTE = "Shaded pavement stayed cooler than sunlit pavement all afternoon."


@pytest.mark.parametrize("title, problem", [
    ("", "P1 needs a title"),
    ("   ", "P1 needs a title"),
    ("Shade cooled the pavement\nall afternoon", "Keep the title of P1 on one line"),
    (" ".join(["shade"] * 17), "Shorten the title of P1 to about 12 words"),
    ("E3", "The title of P1 is only an identifier"),
    ("Evidence E3.", "The title of P1 is only an identifier"),
    ("Quote P0123456789abcdef", "The title of P1 is only an identifier"),
    (QUOTE, "The title of P1 copies its quote"),
    (f"“{QUOTE.lower()}”", "The title of P1 copies its quote"),
    (f"Observers say {QUOTE}", "The title of P1 copies its quote"),
    ("No relevant information about pavement", "The title for P1 says the passage has nothing"),
    ("This passage does not address street trees", "The title for P1 says the passage has nothing"),
])
def test_a_title_is_one_short_line_of_its_own_words(title, problem):
    passages = Passages(passages=[
        Passage(id="P1", source_id="Sa", segment_id="p1-b1", start=0, end=len(QUOTE), text=QUOTE)])
    reply = EvidenceSelections(new_items=[EvidenceSelection(
        passage_id="P1", title=title, claim="Shade cooled one pavement.", kind="supported",
        explanation="")], gaps=[], followup_queries=[])
    issues = selection_issues(reply, passages)
    assert any(issue.startswith(problem) for issue in issues), issues
    # Approval checks the same title on the record, which no longer names the passage.
    evidence = EvidenceSet(gaps=[], items=[EvidenceItem(
        id="E1", title=title, claim="Shade cooled one pavement.", source_id="Sa",
        segment_id="p1-b1", excerpt=QUOTE)])
    assert evidence_title_issues(evidence) + non_answer_issues(evidence)


@pytest.mark.parametrize("title", [
    "Shade kept one pavement cooler than the sun did",
    # Sharing a phrase with the quote is fine; only the whole quote counts as copied.
    "Shaded pavement stayed cooler on one fictional street",
    "No clear air-temperature difference between two sensors",
    "Street trees cut nearby summer air temperatures by about 2°C",
])
def test_a_title_may_share_words_with_its_quote(title):
    passages = Passages(passages=[
        Passage(id="P1", source_id="Sa", segment_id="p1-b1", start=0, end=len(QUOTE), text=QUOTE)])
    reply = EvidenceSelections(new_items=[EvidenceSelection(
        passage_id="P1", title=title, claim="Shade cooled one pavement.", kind="supported",
        explanation="")], gaps=[], followup_queries=[])
    assert selection_issues(reply, passages) == []
    evidence = resolve_selections(reply, passages, EvidenceSet(items=[], gaps=[]))
    assert evidence.items[0].title == title and evidence.items[0].excerpt == QUOTE
    assert evidence_title_issues(evidence) == []


def test_a_title_over_the_length_cap_is_refused_at_approval():
    evidence = EvidenceSet(gaps=[], items=[EvidenceItem(
        id="E1", title="Shade " + "x" * 120, claim="A claim.", source_id="Sa",
        segment_id="p1-b1", excerpt=QUOTE)])
    assert evidence_title_issues(evidence) == [
        "Shorten the title of E1 to about 12 words, at most 120 characters."]


def test_an_evidence_reply_without_usable_titles_is_asked_again(new_run, workspace):
    runtime = new_run()
    original = runtime.recorder.client.model
    attempts = []

    def response(request):
        result = original(request)
        if request["stage"] == "04_evidence":
            attempts.append(request)
            if len(attempts) == 1:
                data = json.loads(result["content"])
                data["new_items"][0]["title"] = ""
                data["new_items"][1]["title"] = "E2"
                result["content"] = json.dumps(data)
        return result

    runtime.recorder.client.model = response
    runtime.execute(auto_approve=True)
    assert runtime.manifest.status == "complete" and len(attempts) == 2
    retry = attempts[1]["messages"][-1]["content"]
    assert "needs a title" in retry and "is only an identifier" in retry
    assert all(item["title"] for item in read_json(runtime.run / "04_evidence/evidence.json")["items"])
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


@pytest.mark.parametrize("title, problem", [
    ("", "E1 needs a title"),
    ("E1", "The title of E1 is only an identifier"),
    ("Nothing relevant to the question", "E1 says nothing relevant was found"),
])
def test_a_reviewer_cannot_approve_a_record_without_a_usable_title(new_run, title, problem):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    evidence = read_json(path)
    evidence["items"][0]["title"] = title
    write_json(path, evidence)
    with pytest.raises(PipelineError, match=problem):
        runtime.validate("04_evidence")


def test_a_reviewers_edited_title_is_consumed_on_approval(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    for _ in range(3):
        runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"
    path = runtime.run / "04_evidence/evidence.json"
    evidence = read_json(path)
    evidence["items"][0]["title"] = "  A reviewer's plainer   title for the first quote "
    write_json(path, evidence)
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    approved = read_json(runtime.run / runtime.latest_review("04_evidence").snapshot
                         / "04_evidence/evidence.json")
    assert approved["items"][0]["title"] == evidence["items"][0]["title"]
    view = (runtime.run / "04_evidence/evidence.md").read_text()
    assert "not a quote): A reviewer's plainer title for the first quote\n" in view
    report = (runtime.run / "report.md").read_text()
    assert "### E1 — A reviewer's plainer title for the first quote\n" in report
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


def test_records_without_titles_are_named_by_their_id_alone():
    source = Source(id="S" + "a" * 12, title="A source", kind="web", location="https://a.org/x",
                    status="read", discovery_queries=["Why?"])
    inventory = SourceInventory(sources=[source], queries=[], follow_ups=[
        FollowUp(id="F1", question="Why?", raised_in_round=0)])
    evidence = EvidenceSet(gaps=[], items=[
        EvidenceItem(id="E1", claim="A claim.", source_id=source.id, segment_id="p1-b1",
                     excerpt="text", answers=["F1"]),
        EvidenceItem(id="E2", title="Changes, causes, and limits", claim="A claim.",
                     source_id=source.id, segment_id="p1-b1", excerpt="text", answers=["F1"])])
    body = ("# Title\n\n## Main claim\n\nA claim. [E1] [E2]\n\n## Supporting analysis\n\n"
            "### Why\n\nIt changed. [E1]\n\n## Disagreements\n\nNone. [E1]\n\n"
            "## Limitations and open questions\n\n- Gap\n\n## Conclusion\n\nDone. [E1]\n")
    markdown, data = provenance(body, evidence, inventory)
    assert "### E1\n" in markdown and "### E2 — Changes, causes, and limits\n" in markdown
    # A title can hold commas, so a list that names one separates records with semicolons.
    assert "Answered by E1; E2 — Changes, causes, and limits. Cited in Main claim" in markdown
    assert [entry["title"] for entry in data["evidence"]] == ["", "Changes, causes, and limits"]
