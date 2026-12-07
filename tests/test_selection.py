"""Which source text reaches the Evidence prompt, and what the model sees of it."""

import json

import pytest
from test_acquisition import guarded_run

from research_pipeline.engine import replay
from research_pipeline.models import Segment
from research_pipeline.sources import select_text
from research_pipeline.storage import PipelineError, read_json, write_json


def segments(*texts):
    return [Segment(id=f"p1-b{i + 1}", text=text) for i, text in enumerate(texts)]


def select(sources, question, room, per_source=6000, keep=None):
    chosen = select_text(sources, question, room, per_source, lambda _, s: len(s.text), keep or {})
    assert sum(len(s.text) for items in chosen.values() for s in items) <= room
    return {source: [s.id for s in items] for source, items in chosen.items()}


def test_a_rare_question_word_outranks_several_common_ones():
    common = [f"The city council discussed city trees at meeting number {i}." for i in range(8)]
    source = segments(*common, "Mycorrhizae were absent from every sampled pit.")
    assert select({"S": source}, "Do city council trees depend on mycorrhizae?", 60) == {"S": ["p1-b9"]}


def test_every_source_keeps_a_share_and_text_stays_in_reading_order():
    long = segments(*[f"Oral singers vary their songs, part {i:02}." for i in range(40)])
    other = segments("An unrelated first note.", "An unrelated second note.", "An unrelated third note.")
    chosen = select({"A": long, "B": other}, "How do oral singers vary songs?", 600)
    assert chosen["B"] == ["p1-b1", "p1-b2", "p1-b3"]
    assert len(chosen["A"]) >= 10 and chosen["A"] == sorted(chosen["A"], key=lambda i: int(i[4:]))


def test_kept_segments_survive_a_tight_budget_and_an_impossible_one_is_reported():
    source = segments("Oral singers vary songs.", "Oral singers vary their songs often.", "A quiet footnote here.")
    assert "p1-b3" in select({"S": source}, "oral singers songs", 50, keep={"S": {"p1-b3"}})["S"]
    with pytest.raises(PipelineError, match="Pin fewer segments"):
        select({"S": source}, "oral singers songs", 40, keep={"S": {"p1-b2", "p1-b3"}})


def long_source(number, count=60):
    return [f"Source {number} paragraph {i}: \"inspectable\" context routing is described here with notes. " * 8
            for i in range(count)]


def evidence_prompts(runtime):
    """Recorded Evidence prompts with their artifacts, first round first."""
    requests = [read_json(path)["request"] for path in (runtime.run / "recordings").glob("*.json")]
    prompts = [(request["messages"], json.loads(request["messages"][1]["content"])["artifacts"])
               for request in requests if request.get("stage") == "04_evidence"]
    return sorted(prompts, key=lambda pair: len(pair[1]["04_evidence/previous_evidence.json"]["items"]))


def test_long_sources_fill_the_prompt_without_exceeding_it_even_in_a_followup(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, paragraphs=[long_source(n) for n in range(6)])
    runtime.execute(resume=True)
    [(messages, artifacts)] = evidence_prompts(runtime)
    assert 50_000 < sum(len(message["content"]) for message in messages) <= 60_000
    groups = artifacts["04_evidence/passages.json"]["sources"]
    assert [group["host"] for group in groups] == ["source0.org", "source1.org", "source2.org"]
    assert "04_evidence/passage_index.json" not in artifacts
    index = read_json(runtime.run / "04_evidence/passage_index.json")["passages"]
    assert [pair for group in groups for pair in group["passages"]] == [[p["id"], p["text"]] for p in index]

    # Approve six long quotations from the weakest-ranked place: the end of the selection.
    path = runtime.run / "04_evidence/evidence.json"
    cited = index[-6:]
    write_json(path, {"items": [{
        "id": f"E{i + 1}", "title": "A reviewed finding from a long source",
        "claim": "A reviewed claim.", "kind": "supported", "explanation": "x" * 800,
        "source_id": p["source_id"], "segment_id": p["segment_id"], "excerpt": p["text"],
    } for i, p in enumerate(cited)], "gaps": [], "followup_queries": ["one query", "two query"]})
    runtime.execute(resume=True)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "03_read"
    documents = {d["source"]["id"]: {s["id"] for s in d["segments"]}
                 for d in read_json(runtime.run / "03_read/documents.json")["documents"]}
    assert len(documents) == 5 and all(documents.values())
    assert all(p["segment_id"] in documents[p["source_id"]] for p in cited)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"
    messages, artifacts = evidence_prompts(runtime)[-1]
    assert 50_000 < sum(len(message["content"]) for message in messages) <= 60_000
    assert len(artifacts["04_evidence/previous_evidence.json"]["items"]) == 6


def test_a_reviewer_can_pin_a_segment_that_ranking_left_out(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, paragraphs=[long_source(n) for n in range(6)])
    path = runtime.run / "03_read/sources.json"
    inventory = read_json(path)
    source = inventory["sources"][0]
    chosen = {s["id"] for s in read_json(runtime.run / "03_read/documents.json")["documents"][0]["segments"]}
    omitted = next(f"p1-b{i}" for i in range(source["total_segments"], 0, -1) if f"p1-b{i}" not in chosen)
    source["pinned_segments"] = ["p1-b999"]
    write_json(path, inventory)
    with pytest.raises(PipelineError, match="pins unknown segments: p1-b999"):
        runtime.execute(resume=True)
    source["pinned_segments"] = [omitted]
    write_json(path, inventory)
    runtime.execute(resume=True)
    index = read_json(runtime.run / "04_evidence/passage_index.json")["passages"]
    assert any(p["source_id"] == source["id"] and p["segment_id"] == omitted for p in index)
    runtime.execute(resume=True, auto_approve=True)
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()
