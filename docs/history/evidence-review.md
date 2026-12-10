# Saved Evidence review: exact quotation failures

> Incident write-up from 1 December 2026, kept as written. It describes a private live run and the code of that day; later versions changed much of what it describes. The [decision log](../decision-log.md) says what changed and why.

Investigated on 1 December 2026 in guarded run `2026-12-01-017a49e49f`.

## Diagnosis

The source-acquisition guardrails reached three readable sources from four attempted
sources, including one access denial. The run then stopped when Evidence approval checked
its quotations against the approved selected source segments.

This was not an exhausted request budget or truncated JSON. The saved run had used one
of eight model requests; the response used 3,168 of 4,000 output tokens and parsed as six
evidence items. Matching saved searches explain the zero new search-request count.

- **E3:** the quotation omitted the word “our” from the company's actual sentence. It
  therefore failed the deliberate exact-substring check despite being similar in meaning.
- **E6:** the model supplied altered text, ellipses, and an added sentence absent from the
  cited segment. Labeling an item as an inference does not permit inventing its quotation.

The model also overstated some relationships. A manufacturer describing its incorporation
of laser cutting is not evidence that it invented laser cutting. A university describing
ongoing HVAC research does not demonstrate completed deployment or measured energy savings.
Company and university self-reports require attribution and independent scrutiny.

The old dashboard hid the saved records after a review error, disabled their editor, and
offered Retry/Rerun. Its “linked to excerpts” counter counted associations rather than
successful validation. That made a recoverable handoff look like failed generation.

## Dashboard changes

Evidence now displays a deterministic validation count and per-record status. A mismatch
shows the cited source segment next to the proposed quotation, with an action to inspect
the full saved text. Missing source and segment IDs appear distinctly. A passing check
means exact source/segment/quote integrity, not semantic truth or historical priority.

The dashboard validates Evidence before resuming its review interrupt. An invalid handoff
stays at review, remains editable, and cannot be approved. No model call is needed to
compare saved text or validate an edit. Unsupported items should be removed and captured
as gaps; do not edit source text to make a proposed quotation pass.

For an already failed Evidence review, **Reopen Evidence review** verifies the saved review
checkpoint and unchanged upstream approvals, archives the failed handoff/error/usage under
`factory/review-recovery/`, and restores its review status. It does not generate, approve,
or spend requests. A stale review token is rejected, including if it changes while queued.
Failed generation without a saved review checkpoint cannot use this recovery path.

These interface changes do not change the core implementation hash or saved recordings.
The same core validators remain authoritative. Core/CLI review failures can still mark a
run failed; the dashboard supplies the explicit recovery path. No fuzzy matching, silent
quotation repair, automatic deletion, or model switch was introduced.

## Correction of this run

Assistant review restored E3's exact source sentence, removed unsupported E6, narrowed the
other claims to what the reviewed passages establish, and recorded the limits of company
self-reports, ongoing research, and historical context. Five records now pass mechanical
citation checks. Proposed follow-up searches were preserved for the user to review.

The original provider response and source text are intact. Inspect:

| Private run path | Purpose |
| --- | --- |
| `recordings/*.json` | Original requests and provider responses |
| `factory/review-recovery/*/evidence.json` | Six-item handoff before correction |
| `factory/review-recovery/*/incident.json` | Original failure, hash, and usage |
| `factory/assistant-evidence-correction.json` | Correction rationale and before/after hashes |
| `04_evidence/evidence.json` | Corrected authoritative handoff awaiting user approval |
| `04_evidence/evidence.md` | Generated inspection view |

No external calls were permitted during repair. Counts remained one model request, zero
new searches, and two downloads. Earlier Scope/Discover/Read approvals still match. These
are assistant corrections, not proof that raw model output was correct or that an
independent human has reviewed the claims. A complete live report remains pending.

## Validation and learning

115 tests pass. Added checks cover bad excerpts, missing source/segment IDs, preflight
rejection without execution, stale recovery actions, reopening a real failed review,
consuming reviewed edits without repeated Evidence generation, exact replay after recovery,
and rejecting an attempt to reopen failed generation as review. Ruff and JavaScript syntax
checks pass. An offline browser exercise verified mismatch display, disabled approval,
reopening, editing/saving, and resumption into Draft. The live run was inspected at review
without approving it or making more paid calls.

Learning exercise: compare the archived E3 and E6 with their source segments. Explain why
one can be corrected mechanically while the other should be removed or researched further.
Then compare E2's original claim with its corrected attribution. Why can a quotation match
perfectly while its claim still overstates the source? What does the ICM handoff preserve,
and why does a separate LangGraph review node avoid repeating generation?

See the [machine-readable check record](evidence-review-validation.json). This single
incident provides no controlled model comparison; evaluating another model would require
the same source inputs, explicit quality criteria, and separately authorized live requests.
