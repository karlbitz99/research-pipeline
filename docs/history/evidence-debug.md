# Pilot-run Evidence failure: diagnosis and recovery

> Incident write-up from 1 December 2026, kept as written. It describes a private live run and the code of that day; later versions changed much of what it describes. The [decision log](../decision-log.md) says what changed and why.

Run: `2026-12-01-46e168c5ef`, investigated on 1 December 2026.

## What failed

The dashboard reported “Model output remained invalid or unavailable after two attempts.”
Both saved Evidence responses were successful HTTP responses but invalid JSON. Each used
exactly **2,000 completion tokens** and ended inside a string. Only **3 of 8 model requests**
had been used (Scope plus two Evidence attempts). The request-count cap was not exhausted;
the per-response output allowance was too small for the answer being generated.

The adapter already preserves each response and validates its schema. Its generic final
error obscured the difference between truncation, invalid structure, and service failure.
Repeating an unchanged request can reuse its malformed response from the recording cache.
Increasing the model-call count alone cannot lengthen a response.

## Why the search warning persisted

Scope planned three queries. This older dashboard run saved a two-search cap, so Discover
ran the first two and recorded an omission for the third. The warning belongs to the saved
source inventory and remains visible when revisiting Discover or Read. Viewing it does not
make another search. This local cap is separate from the SerpApi account quota.

Counters are cumulative across reruns. A larger cap permits more calls but does not execute
omitted queries automatically. Rerunning Discover with a larger cap can revisit the query
list, reuse successful cached searches, and invalidate dependent outputs. The existing
pilot run deliberately retains its two-search cap; recovery did not spend more searches.

## Changes

- New dashboard runs allow **4,000 output tokens** and **5 searches**, while retaining
  **8 model requests** and **3 processed sources**. Values are editable before starting.
- Failed-stage diagnostics inspect saved JSON and reported token usage. The UI explains
  output truncation separately from request counts and replaces the misleading idle spinner.
- The rerun dialog exposes model-call, search-call, and output-token limits. Settings change
  only through a new generation; earlier manifests and a settings-change record are preserved.
- The ICM Evidence contract requests at most six concise records and contiguous exact
  quotations. This is an instruction to the model, not a hard cardinality guarantee.
- Search warnings explain their saved-history meaning and the omitted initial queries.

No model, provider, core Python module, or dependency was changed. The core implementation
hash remains `4d47398d23e49f47785bd11a14bedae692c17cc5404d5dec0289b85706d5e91a`.
Both original published examples still replay successfully using their frozen contracts.

## Live recovery and its limits

Only Evidence was rerun, using the same `Qwen/Qwen3-32B:deepinfra` model through SDK provider
`auto`. Generation 2 used a 4,000-token allowance and the original eight-call cap. The first
reply still exceeded the compactness instruction and was cut off while listing many items.
The second returned valid JSON with six items, using 1,609 completion tokens. Total model
requests rose from **3 to 5**; searches remained **2**, source fetches **3**.

The first repaired JSON response was not ready to approve. Mechanical checking found an
abbreviated quotation and an excerpt attached to the wrong source/segment. Assistant review:

- replaced the abbreviated Kenner quotation with contiguous text from its approved segment;
- attached the lighting quotation to the UC passage where it actually occurs and narrowed
  its claim to the article's attribution;
- removed an incomplete passage that did not identify the invention and an unsupported
  attribution to Mel Schulman;
- flagged the selected sources' conflicting 1951/1952 medical-history dates and the distinction
  between a university alumni connection and an invention's geographic origin.

Four records now pass exact-excerpt checks. These are **assistant-corrected artifacts**,
not evidence that the raw model output was fully correct. They await human review. A matching
quotation establishes provenance to the approved text, not historical truth or full coverage.
The original responses are intact; corrections are not silently substituted into recordings.

Inspect these private local files in the run directory:

| File | Purpose |
| --- | --- |
| `recordings/*.json` | Original provider requests and responses, including all truncations |
| `history/dashboard-before-2/manifest.json` | Settings and usage before the rerun |
| `factory/dashboard-rerun-2.json` | Requested output-limit change |
| `history/assistant-review-2/evidence-before.json` | Six-item model output before assistant corrections |
| `factory/assistant-evidence-review.json` | Correction rationale, ID mapping, and before/after hashes |
| `factory/dashboard-recovery-validation.json` | Current stage, usage, and excerpt-validation result |
| `04_evidence/evidence.json` | Four-item authoritative handoff awaiting human approval |

## Verification

**82 tests passed**, including 29 dashboard cases. The new cases cover truncation diagnosis,
recovery under a larger response allowance, saved settings, cap changes through reruns,
search omission and cache reuse, and both original published replays. Ruff and JavaScript
syntax checks passed. Browser checks confirmed the new defaults, rerun dialog, warning
explanation, and recovered Evidence view. No additional model call was made for the assistant
corrections, and earlier Scope/Discover/Read approvals still match their saved hashes.

A different model may improve instruction-following or evidence selection, but this incident
does not provide a comparison between models. Fixing and observing the limits first gives
an interpretable baseline for a later evaluation. A complete live report remains pending.
