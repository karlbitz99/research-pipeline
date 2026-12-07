"""Guardrails use mocked service boundaries, actual graph/checkpoints, and strict replay."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from research_pipeline.acquisition import SourceFetchError
from research_pipeline.adapters import FixtureClient, Recorder
from research_pipeline.engine import Runtime, derive_run, make_run, replay, rerun
from research_pipeline.models import ResearchBrief, Settings
from research_pipeline.sources import fetch_public
from research_pipeline.storage import PipelineError, read_json, write_json


def guarded_run(workspace, monkeypatch, *, count=6, blocked=(), temporary=(), budget=8,
                target=3, same_host=False, repeats=False, min_prose=0, paragraphs=None, picks=(),
                titles=None, snippets=None, picked=()):
    """A live-mode run whose stand-in pages are served by a scripted client.

    The stand-ins have no search preview, which leaves Read too few words to judge whether a
    page bears on its title. A test that wants the check gives `titles` and `snippets` by index.
    `picks` are reserve positions and `picked` URL endings, made reviewer picks at Discover.
    """
    payload = read_json(workspace / "fixtures/architecture.json")
    original = payload["sources"]
    payload["sources"] = [{
        "url": f"https://{'one.example.org' if same_host else f'source{index}.org'}/doc{index}",
        "title": (titles or {}).get(index, f"LangGraph and ICM research source {index}"),
        "paragraphs": (paragraphs[index] if paragraphs else ["Identical source content."] if repeats else
                       [f"Distinct research source {index}: inspectable context, routing, and evidence."]),
    } for index in range(count)]
    previews = {source["url"]: (snippets or {}).get(index, "")
                for index, source in enumerate(payload["sources"])}
    payload["facts"] = []
    # These stand-in sources answer every search, follow-ups included.
    payload.pop("follow_up_sources"), payload.pop("follow_up_facts")
    write_json(workspace / "fixtures/architecture.json", payload)
    fixture = FixtureClient(workspace / "fixtures/architecture.json")
    events = []
    urls = [source["url"] for source in payload["sources"]]

    class Client:
        model = fixture.model

        def search(self, request):
            result = fixture.search(request)
            for item in result["organic_results"]:
                item["snippet"] = previews[item["link"]]
            return result

        def fetch(self, request):
            index = urls.index(request["url"])
            events.append(index)
            if index in blocked:
                raise SourceFetchError("Source returned HTTP 403.", status=403, kind="access_denied")
            if index in temporary and events.count(index) == 1:
                raise SourceFetchError("Source returned HTTP 429.", status=429, kind="rate_limited",
                                       retryable=True, retry_after=2)
            return fixture.fetch(request)

    client = Client()
    monkeypatch.setattr("research_pipeline.engine.LiveClient", lambda manifest: client)
    monkeypatch.setattr("research_pipeline.adapters.time.sleep", lambda delay: None)
    settings = Settings()
    settings.limits.target_sources, settings.limits.fetch_requests = target, budget
    settings.limits.min_source_prose = min_prose  # The stand-in sources are one line long.
    path = make_run(workspace, ResearchBrief(question=payload["question"]), "live", settings)
    runtime = Runtime(workspace, path)
    runtime.execute()
    runtime.execute(resume=True)
    if picks:
        pick(runtime, *picks)
    if picked:
        pick_urls(runtime, *picked)
    runtime.execute(resume=True)
    return runtime, events, original


def pick(runtime, *positions):
    """Do what Use this source does at Discover review: put reserves first, marked as picks."""
    path = runtime.run / "02_discover/sources.json"
    inventory = read_json(path)
    chosen = [inventory["candidates"][index] | {"reviewer_pick": True} for index in positions]
    ids = {source["id"] for source in chosen}
    inventory["candidates"] = [s for s in inventory["candidates"] if s["id"] not in ids]
    inventory["sources"] = chosen + inventory["sources"]
    write_json(path, inventory)


def pick_urls(runtime, *endings):
    """Make the reserves whose URLs end this way reviewer picks, wherever ranking put them."""
    path = runtime.run / "02_discover/sources.json"
    inventory = read_json(path)
    chosen = [source | {"reviewer_pick": True} for source in inventory["candidates"]
              if source["location"].endswith(endings)]
    ids = {source["id"] for source in chosen}
    inventory["candidates"] = [s for s in inventory["candidates"] if s["id"] not in ids]
    inventory["sources"] = chosen + inventory["sources"]
    write_json(path, inventory)


def accept_limited(runtime, reason="The user accepts a narrow demonstration with these available sources."):
    path = runtime.run / "03_read/coverage.json"
    data = read_json(path)
    data.update(decision="continue_limited", reason=reason)
    write_json(path, data)


def test_403s_are_replaced_and_not_counted_as_usable(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, blocked=(0, 1))
    inventory = read_json(runtime.run / "03_read/sources.json")
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert calls == [0, 1, 2, 3, 4]
    assert coverage["usable_sources"] == 3 and coverage["sufficient"]
    assert len(inventory["sources"]) == 5
    assert [source["status"] for source in inventory["sources"][:2]] == ["unavailable"] * 2
    assert len(inventory["replacements"]) == 2
    assert len(inventory["candidates"]) == 1
    assert runtime.manifest.usage.fetch_requests == 5
    assert runtime.manifest.usage.model_requests == 1
    runtime.execute(resume=True, auto_approve=True)
    copied = replay(workspace, runtime.run)
    assert copied.manifest.status == "complete"
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()
    assert copied.manifest.usage.external_requests == 0


def test_terminal_access_denials_are_not_downloaded_again_on_rerun(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, blocked=(0, 1))
    before = list(calls)
    rerun(workspace, runtime.run, "03_read")
    assert calls == before
    assert runtime.manifest.usage.fetch_requests == 5


def test_transient_failure_honors_retry_after_and_records_both_attempts(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, temporary=(0,))
    assert calls == [0, 0, 1, 2]
    assert runtime.manifest.usage.fetch_requests == 4
    inventory = read_json(runtime.run / "03_read/sources.json")
    assert inventory["sources"][0]["attempts"] == 2
    runtime.execute(resume=True, auto_approve=True)
    assert (replay(workspace, runtime.run).run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_fetch_budget_stops_replacements_and_requires_a_choice(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, blocked=(0, 1), budget=3)
    assert calls == [0, 1, 2]
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert coverage["usable_sources"] == 1 and not coverage["sufficient"]
    with pytest.raises(PipelineError, match="Coverage is below target"):
        runtime.execute(resume=True)
    assert runtime.manifest.status == "awaiting_review"
    assert runtime.manifest.usage.model_requests == 1
    assert not runtime.can_find_more()
    accept_limited(runtime)
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert "Limited source coverage explicitly accepted" in (runtime.run / "report.md").read_text()
    assert "HTTP 403" in (runtime.run / "report.md").read_text()
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_zero_documents_cannot_be_overridden_with_limited_choice(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, blocked=range(6))
    assert len(calls) == 6
    accept_limited(runtime)
    with pytest.raises(PipelineError, match="No usable source text"):
        runtime.execute(resume=True)
    assert not (runtime.run / "04_evidence/evidence.json").exists()


def test_forged_coverage_flag_and_stale_acknowledgement_are_recomputed(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, blocked=(0, 1), budget=3)
    path = runtime.run / "03_read/coverage.json"
    data = read_json(path)
    data.update(sufficient=True, usable_sources=99)
    write_json(path, data)
    with pytest.raises(PipelineError, match="Coverage is below target"):
        runtime.execute(resume=True)
    assert read_json(path)["usable_sources"] == 1
    accept_limited(runtime)
    text = next((runtime.run / "03_read/texts").glob("*.md"))
    text.write_text(text.read_text() + "\nAdditional reviewed source text.\n")
    with pytest.raises(PipelineError, match="Coverage is below target"):
        runtime.execute(resume=True)
    assert read_json(path)["decision"] == "pending"


def test_same_origin_and_duplicate_content_do_not_establish_coverage(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, same_host=True)
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert coverage["distinct_origins"] == 1 and not coverage["sufficient"]
    assert len(read_json(runtime.run / "03_read/documents.json")["documents"]) == 6


def test_identical_text_at_different_urls_is_counted_once(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, repeats=True)
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert coverage["usable_sources"] == 1
    assert any(source["status"] == "duplicate" for source in read_json(runtime.run / "03_read/sources.json")["sources"])


def test_one_recovery_round_is_bounded_and_replayable(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, count=2, target=3)
    assert runtime.can_find_more()
    path = runtime.run / "03_read/coverage.json"
    data = read_json(path)
    data.update(decision="find_more")
    write_json(path, data)
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "02_discover"
    runtime.execute(resume=True)
    assert runtime.manifest.acquisition_round == 1
    assert not runtime.can_find_more()
    accept_limited(runtime)
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert len(runtime.manifest.reviews) == 8
    copied = replay(workspace, runtime.run)
    assert copied.manifest.acquisition_round == 1
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_derivation_inherits_scope_rebases_cache_counts_and_keeps_source_untouched(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, blocked=(0, 1), budget=3)
    original = (runtime.run / "manifest.json").read_bytes()
    settings = Settings()
    settings.limits.target_sources = 3
    settings.limits.min_source_prose = 0
    derived = derive_run(workspace, runtime.run, settings, ("provided.md", b"An explicit local document with additional research text."))
    copied = Runtime(workspace, derived)
    copied.execute()
    assert copied.manifest.pending_stage == "02_discover"
    assert copied.manifest.usage.model_requests == 0
    assert copied.manifest.usage.search_requests == 0
    assert copied.manifest.derived_from == runtime.run.name
    assert (runtime.run / "manifest.json").read_bytes() == original
    copied.execute(resume=True)
    assert read_json(derived / "03_read/coverage.json")["sufficient"]
    copied.execute(resume=True, auto_approve=True)
    assert copied.manifest.status == "complete"
    assert (replay(workspace, derived).run / "report.md").read_bytes() == (derived / "report.md").read_bytes()


def test_retry_after_beyond_wait_cap_does_not_sleep_or_repeat(new_run, monkeypatch):
    runtime = new_run()
    calls, waits = [], []

    class Client:
        def fetch(self, request):
            calls.append(request)
            raise SourceFetchError("Source returned HTTP 429.", status=429, retryable=True, retry_after=120)

    monkeypatch.setattr("research_pipeline.adapters.time.sleep", waits.append)
    recorder = Recorder(runtime.run, runtime.manifest, runtime.save, Client())
    with pytest.raises(SourceFetchError):
        recorder.fetch("https://example.org/document")
    assert len(calls) == 1 and waits == []


def test_candidates_come_from_every_query_before_selection(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch)
    inventory = read_json(runtime.run / "02_discover/sources.json")
    all_candidates = inventory["sources"] + inventory["candidates"]
    assert len(all_candidates) == 6
    assert all(len(source["discovery_queries"]) == 2 for source in all_candidates)
    assert all(source["rank_reason"] for source in all_candidates)


@pytest.mark.parametrize("status,retry_after,retryable", [(403, None, False), (429, "2", True), (503, "120", True)])
def test_http_status_and_retry_after_are_preserved(monkeypatch, status, retry_after, retryable):
    class Response:
        def __init__(self):
            self.status = status

        def getheader(self, name, default=None):
            return retry_after if name == "Retry-After" else default

    class Connection:
        def __init__(self, *args):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr("research_pipeline.sources.public_addresses", lambda *args: ["8.8.8.8"])
    monkeypatch.setattr("research_pipeline.sources.PinnedHTTPConnection", Connection)
    with pytest.raises(SourceFetchError) as error:
        fetch_public("https://example.org/document", 1000)
    assert error.value.status == status
    assert error.value.retryable == retryable
    assert error.value.retry_after == (int(retry_after) if retry_after else None)


def test_cli_records_explicit_limited_coverage_in_separate_process(new_run, workspace):
    runtime = new_run()
    runtime.execute()
    runtime.execute(resume=True)
    path = runtime.run / "02_discover/sources.json"
    data = read_json(path)
    data["sources"], data["candidates"] = data["sources"][:1], []
    write_json(path, data)
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.pending_stage == "03_read"
    env = os.environ | {"RESEARCH_WORKSPACE": str(workspace),
                        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    process = subprocess.run([sys.executable, "-m", "research_pipeline.cli", "review", runtime.run.name,
                              "--approve", "--accept-limited", "A deliberately narrow teaching example.",
                              "--auto-approve"], env=env, capture_output=True, text=True, timeout=30)
    assert process.returncode == 0, process.stdout + process.stderr
    assert "A deliberately narrow teaching example." in (runtime.run / "report.md").read_text()


def test_unknown_manifest_cannot_select_an_untrusted_runtime(new_run, workspace):
    runtime = new_run()
    path = runtime.run / "manifest.json"
    data = read_json(path)
    data["implementation_sha256"] = "untrusted.module.from.source"
    write_json(path, data)
    with pytest.raises(PipelineError, match="No trusted runtime"):
        Runtime(workspace, runtime.run)


def test_legacy_runtime_integrity_is_verified(monkeypatch):
    from research_pipeline.compat import legacy_module
    engine = legacy_module()
    monkeypatch.setattr(engine, "implementation_hash", lambda: "damaged")
    with pytest.raises(PipelineError, match="integrity"):
        legacy_module()


def candidate(index, title, *, host=None, query="", snippet="", **values):
    from research_pipeline.engine import source_id
    from research_pipeline.models import Source
    url = f"https://{host or f'site{index}.org'}/doc{index}"
    return Source(id=source_id(url), title=title, kind="web", location=url, snippet=snippet,
                  discovery_queries=[query] if query else [], **values)


def test_followup_finds_lead_old_reserves_and_every_query_is_represented():
    from research_pipeline.acquisition import rank_followup
    first, second = "memory techniques among singers", "formula density comparison"
    reserves = [candidate(1, "A reserve the reviewer ranked first"),
                candidate(2, "A reserve the reviewer ranked second")]
    found = [candidate(3, "Unrelated page", query=first),
             candidate(4, "Memory techniques of epic singers", query=first),
             candidate(5, "Formula density: a comparison", query=second)]
    ordered = rank_followup(found, reserves, [first, second], [], 10)
    assert ordered == [found[1], found[2], found[0], *reserves]
    assert "matches 3 of 4" in found[1].rank_reason
    assert rank_followup(found, reserves, [first, second], [], 2) == [found[1], found[2]]
    assert rank_followup([], reserves[::-1], [], [], 10) == reserves[::-1]


def test_followup_moves_hosts_that_refused_access_to_the_end():
    from research_pipeline.acquisition import rank_followup
    refused = candidate(1, "Refused", host="closed.org", status="unavailable", failure_kind="access_denied")
    found = [candidate(2, "Matching topic page", host="closed.org", query="matching topic"),
             candidate(3, "Other", query="matching topic")]
    reserve = candidate(4, "Reserve")
    assert rank_followup(found, [reserve], ["matching topic"], [refused], 10) == [found[1], reserve, found[0]]


def test_likely_copies_are_fallbacks_rather_than_selected_sources():
    from research_pipeline.acquisition import pair_copies, same_work, select_initial
    snippet = "The same forty-character snippet appears on both of these sites."
    original = candidate(1, "An essay about epic singers", snippet=snippet)
    copy = candidate(2, "Essay archive", snippet=snippet)
    other = candidate(3, "Something else entirely")
    ordered = pair_copies([original, other, copy])
    assert ordered == [original, copy, other]
    assert copy.rank_reason.startswith(f"Possible copy of {original.id}")
    assert select_initial(ordered, 2) == ([original, other], [copy])
    assert same_work(candidate(4, "Memory in Oral Traditions: The Psychology"),
                     candidate(5, "Memory in oral traditions - the psychology"))
    assert not same_work(candidate(6, "A long annual report, part 1"), candidate(7, "A long annual report, part 2"))
    assert not same_work(candidate(8, "One book title, many sections", host="a.org"),
                         candidate(9, "One book title, many sections", host="a.org"))


@pytest.mark.parametrize("blocked,expected", [((), [0, 2, 3]), ((0,), [0, 2, 3, 1])])
def test_read_downloads_a_copy_only_when_the_original_failed(workspace, monkeypatch, blocked, expected):
    from research_pipeline import engine
    monkeypatch.setattr(engine, "same_work", lambda a, b: {a.title[-1], b.title[-1]} == {"0", "1"})
    monkeypatch.setattr("research_pipeline.acquisition.same_work", engine.same_work)
    runtime, calls, _ = guarded_run(workspace, monkeypatch, count=4, blocked=blocked)
    assert calls == expected
    inventory = read_json(runtime.run / "03_read/sources.json")
    assert [source["title"][-1] for source in inventory["candidates"]] == ([] if blocked else ["1"])


BANNER = ["Skip to main content. This site uses cookies to improve your experience. "
          "By continuing you agree to our cookie policy and terms of use."]


def prose(index):
    return [f"Source {index} paragraph {n} explains how inspectable routing and context help. " * 4
            for n in range(5)]


def test_prose_is_measured_in_full_sentences_and_in_scripts_without_spaces():
    from research_pipeline.acquisition import prose_chars
    assert prose_chars("Home About Contact Login Search Menu Privacy Terms Help") == 0
    assert prose_chars("Rubin, D. C. 1995. Oxford. ISBN 0195082117.") == 0
    sentence = "This is a complete sentence with more than eight words in it."
    assert prose_chars(f"{sentence} Menu. {sentence}") == 2 * len(sentence)
    assert prose_chars("研究者は同じ歌の異なる演奏を比較して記録した。これは短い。") >= 20


def test_thin_pages_do_not_count_and_read_moves_to_the_next_reserve(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, count=5, min_prose=1200,
                                    paragraphs=[prose(0), BANNER, prose(2), prose(3), prose(4)])
    assert calls == [0, 1, 2, 3]
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert (coverage["usable_sources"], coverage["thin_sources"], coverage["sufficient"]) == (3, 1, True)
    assert any("does not count" in issue for issue in coverage["issues"])
    sources = read_json(runtime.run / "03_read/sources.json")["sources"]
    assert [source["quality"] for source in sources] == ["ok", "thin", "ok", "ok"]
    # Editing the label cannot bypass the measurement.
    sources_path = runtime.run / "03_read/sources.json"
    data = read_json(sources_path)
    data["sources"][1]["quality"] = "ok"
    write_json(sources_path, data)
    runtime.validate("03_read")
    assert read_json(sources_path)["sources"][1]["quality"] == "thin"
    runtime.execute(resume=True, auto_approve=True)
    copied = replay(workspace, runtime.run)
    assert (copied.run / "report.md").read_bytes() == (runtime.run / "report.md").read_bytes()


def test_only_thin_sources_need_an_explicit_reason(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, count=1, target=1, min_prose=1200, paragraphs=[BANNER])
    with pytest.raises(PipelineError, match="Coverage is below target"):
        runtime.execute(resume=True)
    runtime.review_coverage("continue_limited", "This short notice is itself the subject of the question.")
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"


def test_a_supplied_document_counts_at_any_length(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, count=1, target=1, min_prose=1200, paragraphs=[BANNER])
    settings = Settings()
    settings.limits.target_sources = 1
    copied = Runtime(workspace, derive_run(workspace, runtime.run, settings, ("note.md", b"A short note.")))
    copied.execute()
    copied.execute(resume=True)
    assert read_json(copied.run / "03_read/coverage.json")["sufficient"]


def test_followup_reads_one_source_per_query_without_raising_the_target(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch)
    assert calls == [0, 1, 2]
    runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    write_json(path, read_json(path) | {"followup_queries": ["first follow-up", "second follow-up"]})
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "02_discover"
    runtime.execute(resume=True)
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert calls == [0, 1, 2, 3, 4]
    assert coverage["usable_sources"] == 5 and coverage["target_sources"] == 4


def test_reviewer_picks_are_read_with_the_others_then_quoted_and_cited(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, picks=(0, 1))
    inventory = read_json(runtime.run / "03_read/sources.json")
    picked = [source["id"] for source in inventory["sources"] if source["reviewer_pick"]]
    # Coverage was met after three sources, but every approved source is still read.
    assert len(picked) == 2 and len(calls) == 5
    assert [source["status"] for source in inventory["sources"]] == ["read"] * 5
    assert len(inventory["candidates"]) == 1
    runtime.execute(resume=True)
    groups = read_json(runtime.run / "04_evidence/passages.json")["sources"]
    assert [group["source_id"] for group in groups if group["reviewer_pick"]] == picked
    evidence = read_json(runtime.run / "04_evidence/evidence.json")["items"]
    assert {item["source_id"] for item in evidence} >= set(picked)
    runtime.execute(resume=True, auto_approve=True)
    report = (runtime.run / "report.md").read_text()
    assert all(f"[{item['id']}]" in report for item in evidence if item["source_id"] in picked)
    audit = read_json(runtime.run / "06_verify/audit.json")
    assert not any("is not cited" in line for line in audit["limitations"])
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


def test_evidence_that_skips_a_pick_is_asked_again_then_fails(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, picks=(0,))
    client, tasks = runtime.recorder.client, []

    def ignores_picks(request):
        if request["stage"] != "04_evidence":
            return type(client).model(request)
        tasks.append(request["messages"])
        return {"content": json.dumps({"new_items": [], "gaps": [], "followup_queries": []}),
                "usage": {}, "model": "stub"}

    client.model = ignores_picks
    with pytest.raises(PipelineError, match="The reviewer picked these sources"):
        runtime.execute(resume=True)
    assert len(tasks) == 2 and "The reviewer picked S" in tasks[0][0]["content"]
    assert "select at least one passage from each" in tasks[1][-1]["content"]


def test_a_pick_that_cannot_be_downloaded_is_reported(workspace, monkeypatch):
    runtime, calls, _ = guarded_run(workspace, monkeypatch, blocked=(3,), picks=(0,))
    inventory = read_json(runtime.run / "03_read/sources.json")
    assert inventory["sources"][0]["location"].endswith("/doc3")
    assert calls == [3, 0, 1, 2]
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert coverage["sufficient"]
    assert any(issue.startswith("Reviewer pick LangGraph and ICM research source 3")
               for issue in coverage["issues"])


# A reading room's home page, saved in place of the document a search found. Synthetic.
READING_ROOM = [
    "Welcome to the Electronic Reading Room of a national records office. This collection marks "
    "the fiftieth anniversary of a presidential trip abroad, with three city guides, an atlas, "
    "and four leadership profiles prepared for the visit. Each guide gave a brief history of "
    "its city, contemporary maps and photographs, and the points of interest along the tour.",
    "The daily bulletin series began in the spring after the war and continued for five years. "
    "A survey group later recommended a longer format with more analysis, and the new version "
    "carried more graphics as printing technology improved over the following decades.",
    "Aerial collection platforms have played a critical role since the earliest days of flight. "
    "An innovative program in the sixties tested a long-range vehicle modeled on the flight of "
    "birds, and while it never became operational, the concept proved invaluable later on.",
    "Another collection includes a broad sampling of articles from a principal current analysis "
    "series, covering the months when popular opposition erupted across a whole region. Some of "
    "the material is marked as not reviewed, because it was unrelated to the events described.",
    "Visitors can browse the most requested records, read the frequently asked questions, or "
    "submit a request online. New releases are announced on this page every month, together with "
    "a short description of each collection and the number of pages it contains.",
]
MORTALITY = {"title": "Notes on some causes of rising mortality in the USSR",
             "snippet": "Compiled from census data. Soviet medical statistics do not include births "
                        "earlier than 28 weeks following conception, less than 1 kilogram in weight ..."}


def wrapper_run(workspace, monkeypatch, **options):
    """doc3's page is a site's home page; the search found a report on mortality."""
    pages = {3: READING_ROOM}
    return guarded_run(workspace, monkeypatch, min_prose=1200, titles={3: MORTALITY["title"]},
                       snippets={3: MORTALITY["snippet"]},
                       paragraphs=[pages.get(n, prose(n)) for n in range(6)], **options)


def recorded_tasks(runtime, stage):
    return [json.dumps(read_json(path)["request"]["messages"])
            for path in (runtime.run / "recordings").glob("*.json")
            if read_json(path)["request"].get("stage") == stage]


def test_saved_text_that_does_not_match_its_title_is_off_topic(workspace, monkeypatch):
    from research_pipeline.sources import off_topic, topic_match

    home = " ".join(READING_ROOM)
    found, total = topic_match(MORTALITY["title"], MORTALITY["snippet"],
                               "https://records.example.gov/document/1", home)
    assert total >= 6 and off_topic(found, total)
    report = ("Notes on some causes of rising mortality in the USSR. Compiled from census data, "
              "Soviet medical statistics did not include births earlier than 28 weeks following "
              "conception or less than a kilogram in weight.")
    assert not off_topic(*topic_match(MORTALITY["title"], MORTALITY["snippet"],
                                      "https://records.example.gov/document/1", report))
    # Endings fold: "causes" finds "cause" and "mortalities" finds "mortality".
    assert topic_match("Causes of rising mortalities", "", "https://a.org/x",
                       "One cause of the mortality rise.") == (2, 3)
    # Words of the site's own name are on every page of it, so they say nothing.
    assert topic_match("Smithsonian annual report", "", "https://www.smithsonian.org/r",
                       "Smithsonian") == (0, 2)
    # Too few words to go on, and scripts written without spaces, are not judged.
    assert not off_topic(*topic_match("The GULAG", "", "https://a.org/x", home))
    assert topic_match("日本の戦後経済の歴史について", "戦後の日本経済", "https://a.jp/x", home) == (0, 0)


def test_an_off_topic_pick_is_shown_at_read_and_evidence_need_not_quote_it(workspace, monkeypatch):
    runtime, calls, _ = wrapper_run(workspace, monkeypatch, picked=("/doc3",))
    assert calls == [3, 0, 1, 2]
    path = runtime.run / "03_read/sources.json"
    wrapper = read_json(path)["sources"][0]
    assert wrapper["location"].endswith("/doc3") and wrapper["reviewer_pick"]
    assert wrapper["status"] == "read" and wrapper["prose_chars"] >= 1200
    assert wrapper["quality"] == "off_topic"
    assert wrapper["topic_words_found"] * 3 < wrapper["topic_words"]
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert (coverage["usable_sources"], coverage["off_topic_sources"], coverage["sufficient"]) == (3, 1, True)
    [issue] = [issue for issue in coverage["issues"] if MORTALITY["title"] in issue]
    assert issue.startswith(f"Reviewer pick {MORTALITY['title']} ({wrapper['id']}) has saved text")
    assert "Evidence need not quote it" in issue
    # The label is measured on approval, so editing it changes nothing.
    data = read_json(path)
    data["sources"][0]["quality"] = "ok"
    write_json(path, data)
    runtime.validate("03_read")
    assert read_json(path)["sources"][0]["quality"] == "off_topic"

    runtime.execute(resume=True)
    [group] = [group for group in read_json(runtime.run / "04_evidence/passages.json")["sources"]
               if group["source_id"] == wrapper["id"]]
    assert group["reviewer_pick"] and group["quality"] == "off_topic"
    assert not any(f"The reviewer picked {wrapper['id']}" in task
                   for task in recorded_tasks(runtime, "04_evidence"))
    evidence = read_json(runtime.run / "04_evidence/evidence.json")
    assert wrapper["id"] not in {item["source_id"] for item in evidence["items"]}
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert not any(wrapper["id"] in task for task in recorded_tasks(runtime, "05_draft"))
    limitations = read_json(runtime.run / "06_verify/audit.json")["limitations"]
    assert issue in limitations and not any("is not cited" in line for line in limitations)
    report = (runtime.run / "report.md").read_text()
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


def test_off_topic_text_alone_can_go_on_only_as_limited_coverage(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, count=1, target=1, min_prose=1200,
                                titles={0: MORTALITY["title"]}, snippets={0: MORTALITY["snippet"]},
                                paragraphs=[READING_ROOM])
    coverage = read_json(runtime.run / "03_read/coverage.json")
    assert (coverage["usable_sources"], coverage["off_topic_sources"]) == (0, 1)
    with pytest.raises(PipelineError, match="Coverage is below target"):
        runtime.execute(resume=True)
    runtime.review_coverage("continue_limited", "The reviewer will judge this page at Evidence.")
    runtime.execute(resume=True)
    assert runtime.manifest.pending_stage == "04_evidence"


def releasing_model(client, pick_id, first=None):
    """Evidence quotes another source and lists the pick in unusable_picks.

    `first` replaces the first Evidence reply, so a test can see what a retry is told.
    """
    from research_pipeline.context import artifacts_from_messages
    tasks = []

    def model(request):
        if request["stage"] != "04_evidence":
            return type(client).model(request)
        tasks.append(request["messages"])
        groups = artifacts_from_messages(request["messages"])["04_evidence/passages.json"]["sources"]
        other = next(group for group in groups if not group["reviewer_pick"])
        reply = {"new_items": [{"passage_id": other["passages"][0][0], "kind": "supported",
                                "title": "Inspectable context helps a reviewer check the work",
                                "claim": "Inspectable context helps a reviewer.", "explanation": "",
                                "answers": []}],
                 "gaps": [], "followup_queries": [],
                 "unusable_picks": [{"source_id": pick_id, "reason": "Its saved text is only links."}]}
        if first and len(tasks) == 1:
            reply = first(groups)
        return {"content": json.dumps(reply), "usage": {}, "model": "stub"}
    client.model = model
    return tasks


def test_evidence_can_release_a_pick_with_nothing_usable_and_the_draft_need_not_cite_it(
        workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, picks=(0,))
    pick_id = read_json(runtime.run / "03_read/sources.json")["sources"][0]["id"]
    releasing_model(runtime.recorder.client, pick_id)
    runtime.execute(resume=True)
    evidence = read_json(runtime.run / "04_evidence/evidence.json")
    assert evidence["released_picks"] == [
        {"source_id": pick_id, "reason": "Its saved text is only links.", "by": "model"}]
    assert pick_id not in {item["source_id"] for item in evidence["items"]}
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
    assert not any("The reviewer picked these sources" in task
                   for task in recorded_tasks(runtime, "05_draft"))
    limitations = read_json(runtime.run / "06_verify/audit.json")["limitations"]
    assert any(line.endswith(f"({pick_id}) was released at Evidence: Its saved text is only links.")
               for line in limitations)
    report = (runtime.run / "report.md").read_text()
    assert (replay(workspace, runtime.run).run / "report.md").read_text() == report


def test_a_non_answer_is_asked_again_and_a_pick_with_nothing_usable_is_released(workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, picks=(0,))
    pick_id = read_json(runtime.run / "03_read/sources.json")["sources"][0]["id"]

    def non_answer(groups):
        pick = next(group for group in groups if group["source_id"] == pick_id)
        return {"new_items": [{"passage_id": pick["passages"][0][0], "kind": "inference",
                               "title": "What the reviewer's pick says about the question",
                               "claim": "No relevant information on the question was found in "
                                        "this collection.", "explanation": "", "answers": []}],
                "gaps": [], "followup_queries": []}

    tasks = releasing_model(runtime.recorder.client, pick_id, first=non_answer)
    runtime.execute(resume=True)
    assert len(tasks) == 2
    assert "says the passage has nothing relevant. That is a gap, not evidence" in tasks[1][-1]["content"]
    evidence = read_json(runtime.run / "04_evidence/evidence.json")
    assert [item["source_id"] for item in evidence["released_picks"]] == [pick_id]


def test_approving_evidence_needs_each_pick_quoted_or_released_and_no_non_answers(
        workspace, monkeypatch):
    runtime, _, _ = guarded_run(workspace, monkeypatch, picks=(0,))
    runtime.execute(resume=True)
    path = runtime.run / "04_evidence/evidence.json"
    approved = read_json(path)
    pick_id = read_json(runtime.run / "03_read/sources.json")["sources"][0]["id"]
    [quote] = [item for item in approved["items"] if item["source_id"] == pick_id]

    def check(**changes):
        write_json(path, approved | changes)
        runtime.validate("04_evidence")

    check()
    with pytest.raises(PipelineError, match=rf"\({pick_id}\) has no quote. Add one, or release it"):
        check(items=[])
    check(items=[], released_picks=[{"source_id": pick_id, "reason": "Only site links."}])
    with pytest.raises(PipelineError, match="Give the reason"):
        check(items=[], released_picks=[{"source_id": pick_id, "reason": " "}])
    other = read_json(runtime.run / "03_read/sources.json")["sources"][1]["id"]
    with pytest.raises(PipelineError, match=f"names {other}, which is not a reviewer pick"):
        check(released_picks=[{"source_id": other, "reason": "Not useful."}])
    with pytest.raises(PipelineError, match="says nothing relevant was found"):
        check(items=[quote | {"claim": "The passage does not address the question."}])
    check()
    runtime.execute(resume=True, auto_approve=True)
    assert runtime.manifest.status == "complete"
