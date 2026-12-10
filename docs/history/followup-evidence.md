# Follow-up Evidence replaced reviewed corrections

> Incident write-up from 1 December 2026, kept as written. It describes a private live run and the code of that day; later versions changed much of what it describes. The [decision log](../decision-log.md) says what changed and why.

Investigated on 1 December 2026 in `2026-12-01-017a49e49f`, generation 1, round 1.

## Cause

Approving the first Evidence set triggered its two proposed searches. The bounded follow-up
read one additional source: a Brookings case-study PDF. The subsequent
Evidence node generated a fresh candidate set, replacing the active handoff while preserving
earlier approvals in review snapshots and history.

Both recorded Evidence prompts declared only `plan.json`, `documents.json`, and
`coverage.json`. Neither contained the previously approved Evidence or correction rationale.
The model therefore did not receive the five records that had just been reviewed. It
reintroduced broader claims and rewritten quotations. None of the five complete records
was unchanged, although one quotation still matched exactly.

| New candidate | Exact-match problem |
| --- | --- |
| E1 | Quote matched, but the claim broadened again and lost the reviewed self-report qualification |
| E2 | Combined two source sentences into a paraphrase presented as a quotation |
| E3 | Abbreviated the canal sentence with invented ellipsis characters |
| E4 | Stitched and abbreviated pork-packing text with ellipses and changed quotation marks |
| E5 | Abbreviated the new Brookings passage with an ellipsis |

The JSON response was complete and used 1,697 output tokens under the 4,000-token allowance.
Only two of eight model requests had been used. Search/fetch limits were not the cause.
The prior dashboard fix correctly kept this handoff at editable review and blocked approval;
this was not another failed generation or crash.

## Recovery controls

The dashboard now compares current candidates with the most recent approved Evidence.
The unchanged-record count compares the claim, source, segment, excerpt, kind, and explanation;
renumbering an ID alone does not count as changed. **Inspect approved Evidence** opens the
saved snapshot. **Restore approved records** offers an explicit, reviewable replacement.

Restoration verifies the snapshot hash and every approved record against current selected
source segments. It rejects stale review tokens, changed candidate hashes, corrupt snapshots,
and records whose source text no longer matches. It preserves the current candidate output
under `factory/evidence-restores/`, restores the reviewed records, merges open questions,
and keeps new source text available. It makes no external calls and does not approve Evidence.
Additional new-source findings must still be reviewed before inclusion.

The dashboard also states when the single semantic follow-up has been consumed. Additional
proposed queries then remain open questions, and Evidence approval proceeds to Draft.

This patch leaves the core runtime and saved prompts unchanged. The model still generates
a full candidate set on follow-up; the interface exposes drift and supplies an explicit
recovery path. It does not silently repair invented quotations or guarantee raw model quality.
A future core version could carry an approved evidence ledger forward and have the model
select from deterministic passage IDs, with Python copying the exact text. That requires
versioned prompt/schema changes and separate replay and live validation.

## This run after review

The five previously approved records were restored unchanged. Assistant review added a
sixth record from Brookings segment `p12-b3`, using a contiguous excerpt and a narrow claim
about a regional innovation hub's role. It does not imply a specific invention,
patent, or measured worldwide impact. Remaining patent/research questions are explicit gaps.

All six records pass mechanical citation validation. Usage remained two model requests,
two searches, and three downloads. Source text, provider recordings, and earlier approvals
were unchanged. Inspect the private run's `factory/assistant-followup-evidence-review.json`
for the correction rationale and hashes; the original follow-up candidates are archived.

The evidence remains awaiting independent user review. A complete live report has not yet
been generated, and exact matching does not establish historical truth or semantic support.

## Verification and learning

119 tests pass. New tests use the real offline follow-up graph to verify restoration of a
reviewed edit, preserved candidates, unchanged request counts, and byte-identical final
report replay. They also reject stale candidate content, damaged approval snapshots, and
changed source segments. Ruff, JavaScript syntax, and browser restoration/edit checks pass.
See the [machine-readable record](followup-evidence-validation.json).

Explain back: Why did saving a review not automatically include it in the next model prompt?
Which ICM contract declares that prompt's working context? Why can an exact quotation
remain valid while its claim becomes broader? How does LangGraph distinguish the follow-up
pass from the earlier review? What would deterministic passage selection guarantee, and
what would still require semantic review?
