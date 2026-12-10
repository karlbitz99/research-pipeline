# Plan: core fixes for problems 2 to 5

> The original plan, written on 2 December 2026 and kept as written. Its status lines describe that day. For current status, see the [roadmap](../roadmap.md).

Status on 2026-12-02: steps 0 to 3 are built as schema 4. Step 4 is not started, because it
needs an approved paid test first. One live run has used schema 4. What it showed is in
"Findings from the first schema 4 live run" below; none of those fixes is built.

Where the build differs from the text below:

- **Copies of one work** (step 1) are fallbacks right behind their original, not ranked last. An
  open copy ranked last could fall out of the pool while its blocked original stayed in.
- **Follow-up goal** (step 1): Read aims for one more source per query, but the target a reviewer
  must meet or waive rises by one, as before.
- **Text selection** (step 3) uses no word stemming. The even share is half the room divided by
  the number of sources, up to 6,000 characters each, instead of a fixed 2,500.
- **Segments quoted by approved Evidence** (step 3) always stay selected, or a follow-up could not
  validate them.
- **Legacy errors** (step 0): errors raised by a bundled runtime are translated, so the dashboard
  shows their real message instead of "operation failed".

With the built code, the labelled run reaches 8 of 11 passages, with or without room set aside
for earlier evidence. The first Evidence prompt would hold about 45,400 characters of source
text.

The problems come from one live user-test run. Every number below was measured offline on
saved downloads, searches, and model responses. No paid calls were made. Most of it is one
run and one small set of labels, so treat it as direction, not proof.

## Summary

| # | Problem | Main cause | Recommended change | Measured effect |
| --- | --- | --- | --- | --- |
| 5 | Follow-up ranks its own finds last | Ranking uses the original question; ties go to older sources | Rank new finds by the query that found them, and put them before old reserves | New finds in the 5 open slots: 1 → 5. The source that mattered: 5th → 1st |
| 2 | Cookie banner counted as a source | Any non-empty text is "usable" | Count only sources with enough full sentences | Separates all 3 junk pages from the other 13 saved pages |
| 3 | Most source text never reaches the model | Weak word matching and a fixed 6,000 characters per source, though the prompt allows 60,000 | Better ranking, one shared budget, compact passage format | Key passages reaching the model: 4 of 11 → 8 of 11, within today's limit |
| 4 | Verify missed an unsupported sentence | Citations are per paragraph; the checker sees the writer's own notes and gives one overall opinion | Cite per sentence, check each sentence against quotes only, optional second model | Not measurable without paid calls; see the test in step 4 |

Step 0 protects saved runs. Steps 1 to 4 then fix problems 5, 2, 3, and 4, in that order.
Release steps 0 to 3 together, and step 4 after its paid test (see "Release").

## Step 0: keep existing runs working (built)

Any edit to a top-level file in `src/research_pipeline/` stops runs made with the current
code from resuming, rerunning, or replaying. Seven saved runs use the current code
(`e4f91eae…`), including both recent live runs, and it is not bundled.

1. Copy all top-level `src/research_pipeline/*.py` files, byte for byte, to `legacy/v3/`.
2. Copy `stages/`, `references/`, `IDENTITY.md`, and `CONTEXT.md` to `legacy/workspace_v3/`.
3. In `compat.py`, add `V3_HASH` to `pinned_version` and `legacy_module`, and send v3 down the
   v2 path in `legacy_rerun`. `freeze_legacy_contracts` already covers three rounds.
4. Give new runs `schema_version=4`.
5. Fix `reopen_evidence` in `dashboard/server.py`. It rewrites a run's manifest with the
   current schema, which adds fields the older runtimes reject. I confirmed that this makes a
   v2 run impossible to open. No saved run is in that state today. Change only `status` and
   `error` in the saved JSON instead. Every new manifest or limit field widens this trap.
6. Add a v3 test next to `test_saved_v2_runtime_is_pinned_and_new_copy_uses_structured_defaults`,
   and one that reopens a failed Evidence review on a legacy run.

**Proven in a scratch copy:** with steps 1 to 3 applied and a simulated core edit, the live run
replayed through v3 with a byte-identical report and no external requests.

## Step 1: follow-up ranking (problem 5, built)

**What happened.** Two follow-up searches found 16 new sources. Five slots were open. Four went
to leftover reserves and one to a new find. `discover()` always passes `plan.question` to
`rank_candidates`, and its stable sort puts older sources first on ties. Re-ranking also
discards any order the reviewer set for the reserves. Read then stops after one more usable
source, so the order decides what gets read.

**Change** (`acquisition.py`, `engine.py`)
- Score each candidate by word overlap with the query that found it. Break ties by search rank.
- In a follow-up round, take new finds in turn from each follow-up query. Then append the old
  reserves in the order the reviewer left them. Keep the preference for different hosts.
- Move hosts that already refused access in this run to the end.
- Let Read aim for one more usable source per follow-up query (at most two), within the same
  source and download caps.
- Mark likely copies of one work and rank them after distinct works. Never drop them, since a
  copy may be the one that downloads. Use an identical snippet, or a near-identical title, on
  different hosts. On 131 saved results this flagged four pairs, all plausible.

**Rejected:** ranking by combined search position only. It put the key source 3rd, not 1st.

**Tests:** new finds beat tied reserves; both queries are represented; reviewer order survives;
a refused host goes last; the recovery round that makes no search keeps its order.

## Step 2: usable means readable prose (problem 2, built)

**What happened.** `assess_coverage` counts any document with a segment. Characters in full
sentences (eight or more words, ending in punctuation) across all 16 pages saved by real runs:

| Pages | Characters in full sentences |
| --- | --- |
| Title-only viewer page, cookie banner, catalogue entry | 0, 204, 861 |
| Next lowest page (thin, but real) | 1,520 |
| The other 12 | 2,986 to 78,825 |

Better extraction will not help the worst two. The downloaded HTML holds only 250 and 783
visible characters, because the article is loaded by JavaScript.

**Change** (`acquisition.py`, `models.py`, `engine.py`, `stages/03_read/CONTEXT.md`)
- Record `prose_chars` and `quality: ok | thin` on each source in `refresh_documents`.
- Count only `ok` sources toward the target, the origin check, and the early stop in `read()`,
  so Read moves on to the next reserve by itself.
- Add a limit `min_source_prose`, default 1,200; 0 turns it off.
- Always count documents the user supplied and demo fixtures.
- Keep thin text available to Evidence. It just does not count. Let **Continue with limited
  coverage** work when only thin sources exist, since some real sources are short.
- Include quality in the coverage signature, so it cannot be edited around.
- Show the engine's flag in the dashboard, and keep the current length warning for older runs.

**Trade-off.** A genuine short page, such as an abstract, will not count by itself. The reviewer
can still accept limited coverage with a reason. This checks form, not relevance or truth.

**Tests:** a cookie banner does not stop Read early; a user document always counts; thin-only
coverage needs a reason; the demo topics still pass.

## Step 3: get the right text to the model (problem 3, built)

**What happened.** I read the full text of the live run's sources and labelled 11 passages that
clearly bear on the question. The model saw 4. Three causes:
- `select_segments` counts matching question words, so common words weigh as much as rare ones.
- Each source gets 6,000 characters whatever its length. The first Evidence prompt used about
  31,500 of the 60,000 characters allowed.
- Passage records repeat IDs and offsets, about 30% on top of the text. They also leave out the
  source's title, so the model cannot tell what it is reading.

| Method | Source text | Passages in prompt | Found |
| --- | --- | --- | --- |
| Current | 25,158 | 32,707 | 4 of 11 |
| Current, 12,000 per source | 49,143 | 63,165 (too big) | 6 of 11 |
| BM25 ranking, same size | 25,139 | 32,701 | 6 of 11 |
| BM25, shared budget | 29,997 | 39,154 | 7 of 11 |
| **BM25, shared budget, compact format** | **40,984** | **43,882** | **8 of 11** |

**Change** (`sources.py`, `reporting.py`, `engine.py`, `stages/04_evidence/CONTEXT.md`)
- Replace word counting with BM25, a standard ranking that favours rare words. Plain Python, no
  new dependency, still deterministic.
- Share one budget across sources. Give each a floor of 2,500 characters, then fill with the
  best remaining segments. Size it from the room left after the other prompt parts, because
  over-limit context raises an error.
- Send passages grouped by source, with the title and host, as ID and text only. Keep the full
  records in a `mechanical` file for Python.
- Show in Read what was left out of each source, with a way to include a segment by hand.

**Rejected:** adding the subquestions to the ranking (5 to 7 of 11 with a shared budget, worse
than the question alone); cutting on sentence boundaries (no gain in recall, and it changes
every segment ID).

**Still missed:** three passages that make the point in different words. Word matching cannot
find these. The next option is a model pass that reads each long source in full and picks
passage IDs. For this run that means about 197,000 characters, or roughly 52,000 input tokens
in four or five extra calls. Decide after the rest is in place.

**Tests:** rare words outrank common ones; every source keeps its floor; the prompt never
exceeds the limit, including in a follow-up with earlier evidence; unknown passage IDs are
still rejected; excerpts stay exact.

## Step 4: check each sentence (problem 4, not started)

**What happened.** The draft said a source "clarifies" something its quote does not say. Verify
replied that all claims were supported. Causes:
- The schema attaches evidence to paragraphs. Half the sentences in this draft (9 of 18), and
  all 9 in another saved draft, had no citation of their own.
- Verify gets the claims and explanations along with the quotes. Two of its four warnings
  repeated caveats already written there.
- It gives one overall opinion, so nothing shows that it looked at any given sentence.
- The same model writes and checks.

**Change** (`models.py`, `reporting.py`, `engine.py`, `adapters.py`, contracts 05 and 06)
1. **Cite per sentence.** Drafts return sentences, each marked `cited`, `reasoning`, or
   `limitation`. A cited sentence needs its own evidence IDs. Python places the markers.
2. **Check per sentence.** Give Verify only each sentence and its quotes. Require one verdict
   per sentence: supported, partly supported, or unsupported, plus the words in the quote that
   support it. Python rejects missing verdicts and any "supporting words" not in the quote.
   An unsupported sentence therefore cannot be waved through without a concrete, checkable
   claim.
3. **Allow a second model.** Read optional `HF_VERIFY_MODEL_ID` and `HF_VERIFY_PROVIDER`. If
   they are unset, say in the audit that one model wrote and checked the report.
4. **Make the result count.** For each flagged sentence, the reviewer sends the draft back for
   editing (one bounded return, no model call) or accepts it with a reason. Automatic mode
   pauses. The report lists accepted exceptions and says where a reviewer edited it.
5. **Reuse the check on Evidence claims.** This addresses problem 1, where a claim is paired
   with the wrong quote. It adds one model call per Evidence round.

**Rejected:** flagging sentences by word overlap with their quotes. The known bad sentence came
10th of 18, so good paraphrase and overreach look the same to it.

**Needs a paid test before it ships.** Build about 20 sentence and quote pairs from synthetic
sources, half with planted errors. Run the current prompt, the new prompt, and the new prompt
with a second model. Ship the per-sentence check only if it catches clearly more planted errors
without flagging many good sentences. Expect a handful of calls; ask before running it.

**Cost.** The check adds no calls in Verify, but its reply is longer. Part 5 adds one call per
Evidence round. The live run already used 8 of its 8 model requests, two of them on provider
failures, so raise the dashboard default to 12 and show retries in the interface.

## Findings from the first schema 4 live run (not built)

One guided live run, with a person approving every gate. It used 5 of 8 model requests, 5 of 5
searches, and 5 of 8 downloads. Every download worked, the limits held, and every quote was
exact. But 8 of the 9 approvals needed edits. Claude wrote replacements for the draft and most
of the evidence records, and the reviewer approved them. This is one run on one topic, so treat
the order as a starting point.

| Priority | Stage | What happened | Likely fix |
| --- | --- | --- | --- |
| 1 | Evidence | The follow-up pass took all 6 new records from the first listed source and none from the 2 sources just fetched, although both were in the prompt | List new sources first, and flag a follow-up that uses none of them |
| 2 | Evidence | Claims did not match their quotes. One quote was a paper title from a reference list | Step 4, part 5, plus the filter in 4 |
| 3 | Evidence | The model repeated the earlier gaps and searches, so both searches that had run were listed as "unperformed" | Drop queries already in `inventory.queries`, and tell the model which ones ran |
| 4 | Read | Reference-list text was sent to the model: 5 of the 40 segments in the first selection | Detect reference lists by form and rank them last |
| 5 | Read | Abstracts and main results were left out. In the follow-up, 3 of 122 segments of a key paper were selected at first, none with its effect sizes | Always include the opening segments, add word variants, and release earlier pins in a follow-up unless a quote needs them |
| 6 | Read | A two-column page was joined line by line into mixed sentences, with no warning | Warn when many lines have a wide inner gap. Later, split the columns |
| 7 | Draft | It overstated the effect, dropped 4 of 21 records, cited a record for the wrong point, and repeated limitations | Step 4, plus a list of unused records at the gate |
| 8 | Discover | Copies filled 3 of the 7 open slots, and an abstract page ranked above the full paper. A preprint was not matched to its published version because the search titles were cut differently | Keep copies outside the slot count, prefer full text, and compare shortened titles by their shared start |
| 9 | Discover | Popular press ranked above a critical review, and a commercial site got the `.edu` bonus | Remove hosting sites from the bonus, and test ranking on the saved searches |
| 10 | Export | References use search titles, 3 of 5 cut off, with no authors or years | Read the `citation_*` tags. All 5 saved pages have a title, authors, and a date |

Notes:

- **Evidence comes first** because every later stage builds on it. The cause of item 1 is a guess:
  source order was not tested on its own.
- **The run gives partial evidence on step 4.** Evidence mistakes were caught by a person, not by
  the pipeline. Verify never saw the model's own draft, because it had been replaced, so
  this run does not show whether Verify would have caught its errors. Part 5 would have had
  mistakes to find.
- **Segment edges.** Segments are cut every 1,200 characters, so one useful number was separated
  from the words that explained it. Cutting on sentences was rejected for ranking in step 3.
  Quote quality is a separate reason to look at it again.
- **Offline first.** Items 3 to 6 and 8 to 10 can be tested on saved downloads and searches
  without paid calls. Items 1, 2, and 7 depend on a model, so they need an approved paid test.
- **Any of these is a core change.** Bundle the current runtime as `legacy/v4` first (see
  "Release"), or the schema 4 runs, including this one, can no longer be replayed.

## Release

- **Keep releases few.** Each installed core version that makes runs is another runtime to
  bundle. Land steps 0 to 3 as one release under schema 4. Before step 4, bundle that version
  as v4 in the same way.
- **Mind the contracts.** The dashboard uses the installed package, but reads `stages/` live. A
  contract edited before the package is rebuilt would change new runs under the old code. Commit
  each step on `master`, but edit contracts last, then rebuild and restart straight away.
- **Do not start live runs** between the first contract edit and the rebuild.
- Update the scripted responses in `FixtureClient` for the new schemas.
- Before release, run the full test suite, Ruff, and `check_submission.py`. Then replay one saved
  run from each of v1, v2, and v3, and compare its report byte for byte.
- Update `architecture.md`, `source-guardrails.md`, `report-quality.md`, and `decision-log.md`.

## Decisions needed

1. **Scope:** decided. Steps 0 to 3 went first.
2. **Step 4 test:** approve a small paid test, and choose a second model if you want one.
3. **Live-run findings:** choose which to build first. Items 3 and 4 are small, and can be tested
   without paid calls.

## Also noticed, not planned

- Some replays label Read as "edited" though the original was not, because replay writes a
  slightly different `sources.json` before restoring the approved one. I did not trace why.
- Rerunning Draft with unchanged inputs returns the same draft from the cache.
