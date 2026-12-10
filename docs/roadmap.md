# Roadmap

Where the project stands and what comes next. Each change so far started from a problem seen in
a real run; the [decision log](decision-log.md) records why it was made. The original plan for
schema 4, with its measurements, is kept in [history](history/core-fixes-plan.md).

## Built

Each schema is a version of the core runtime. Runs keep the schema they were made with, and
older ones replay through a bundled copy of their runtime.

| Schema | Date | What it added |
| --- | --- | --- |
| 1 | November 2026 | The six-stage pipeline, review gates, saved responses, and strict replay |
| 2 | 1 December | Source reserves, a coverage check before Evidence, and one source-recovery round |
| 3 | 1 December | Evidence picks passage IDs and Python copies the quotes; Python renders the report, references, and evidence trail |
| 4 | 2 December | Follow-up finds ranked by the query that found them; thin pages don't count as sources; BM25 text selection under one shared budget |
| 5 | 3 December | Every selected source is read; sources the reviewer picks must be quoted and cited |
| 6 | 4 December | Follow-up questions F1, F2… traced from their sources to the report sections that answer them |
| 7 | 4 December | Evidence and Draft get a larger reply budget when there are more than three research questions |
| 8 | 4 December | Saved pages that don't match their title are flagged; Evidence can release a pick with a reason; "nothing relevant found" is never evidence |
| 9 | 7 December | Each evidence record gets a short plain-English title |

Dashboard-only changes don't need a new schema. The largest so far: approving Evidence in the
dashboard goes on to Draft, and **Search again first** is a separate choice (3 December).

## Next: check each draft sentence against its quotes

Not started. It needs a small paid test first.

In a reviewed live run, the draft said a source "clarifies" something its quote does not say,
and Verify replied that all claims were supported. Four things allow this:

- Evidence attaches to paragraphs, so half the sentences in that draft had no citation of
  their own.
- Verify sees the writer's claims and explanations along with the quotes.
- Verify gives one overall opinion, so nothing shows that it looked at a given sentence.
- The same model writes and checks.

The plan:

1. **Cite per sentence.** The Draft returns sentences, each marked as cited, reasoning, or
   limitation. A cited sentence needs its own evidence IDs.
2. **Check per sentence.** Verify gets only each sentence and its quotes, and must return a
   verdict for every sentence, quoting the words that support it. Python rejects a missing
   verdict, or "supporting words" that aren't in the quote.
3. **Allow a second model** for Verify, through `HF_VERIFY_MODEL_ID` and `HF_VERIFY_PROVIDER`.
   Without one, the audit says that one model wrote and checked the report.
4. **Make the verdict count.** For each flagged sentence, the reviewer sends the draft back for
   one bounded edit or accepts the sentence with a reason. The report lists accepted exceptions.
5. **Reuse the check on Evidence claims**, which catches a claim paired with the wrong quote. This
   adds one model call per Evidence round.

**The test:** about 20 sentence-and-quote pairs from synthetic sources, half with planted errors,
run with the current prompt, the new prompt, and the new prompt with a second model. The change
ships only if it catches clearly more planted errors without flagging many good sentences.

## Fixes from a reviewed live run

A guided schema-4 live run on 2 December, with a person approving every gate, needed edits at 8
of its 9 approvals. None of these fixes is built yet. Items 3 to 6 and 8 to 10 can be tested
offline on that run's saved downloads and searches; items 1, 2, and 7 depend on the model, so
they need a paid test.

| # | Stage | What happened | Likely fix |
| --- | --- | --- | --- |
| 1 | Evidence | The follow-up took all 6 new records from the first listed source and none from the 2 sources just fetched | List new sources first, and flag a follow-up that uses none of them |
| 2 | Evidence | Claims did not match their quotes. One quote was a paper title from a reference list | The per-sentence check above, plus item 4 |
| 3 | Evidence | Searches that had already run were listed again as "unperformed" | Drop queries that already ran, and tell the model which ones did |
| 4 | Read | Reference-list text was sent to the model: 5 of 40 segments | Detect reference lists by their form and rank them last |
| 5 | Read | Abstracts and main results were left out of the text sent to the model | Always include a source's opening segments, and add word variants |
| 6 | Read | A two-column page was joined line by line into mixed sentences, with no warning | Warn when many lines have a wide gap in the middle; later, split the columns |
| 7 | Draft | It overstated the effect, dropped 4 of 21 records, and cited a record for the wrong point | The per-sentence check, plus a list of unused records at the gate |
| 8 | Discover | Copies of one paper filled 3 of 7 open slots, and an abstract page ranked above the full paper | Keep copies outside the slot count and prefer full text |
| 9 | Discover | Popular press ranked above a critical review, and a commercial site got the `.edu` bonus | Remove hosting sites from the bonus, and test ranking on the saved searches |
| 10 | Export | References used search-result titles, often cut off, with no authors or years | Read the pages' `citation_*` metadata tags |

## Small known issues

- Some replays label Read as "edited" though the original was not, because replay writes a
  slightly different `sources.json` before restoring the approved one. The cause isn't traced yet.
- Rerunning Draft with unchanged inputs returns the same draft from the response cache.

## Out of scope

Scanned documents (OCR), audio and images, pages that need a login or JavaScript, paywalled text,
several users at once, and web hosting.
