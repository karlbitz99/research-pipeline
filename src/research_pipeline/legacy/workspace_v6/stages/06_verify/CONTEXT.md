# Verify — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Review standards |
| working | 05_draft/draft.md | Claims and citations |
| working | 04_evidence/evidence.json | Supporting excerpts and caveats |
| mechanical | 03_read/documents.json | Exact source/excerpt validation in Python only |
| mechanical | 03_read/sources.json | Extraction limitations in Python only |

## Process

Mechanically check citation IDs, source IDs, segment IDs, and exact excerpts. Ask the model
to assess semantic support and overstatement against the evidence. The mechanical inputs
are not loaded into the model prompt. Human review remains necessary.

Assess whether the report has a clear main claim, supporting paragraphs, a conclusion
that follows from them, and citations placed beside the supported claims. Flag new facts
introduced in the conclusion, uncited factual paragraphs, invented bibliography details,
and citations that do not support the associated wording. Missing evidence does not itself
establish a contradiction. Python performs exact source/segment/excerpt checks separately;
the absence of raw mechanical inputs from the model prompt is not a missing pipeline check.
Do not claim to have performed mechanical validation that is outside the model's context.

## Outputs

`06_verify/audit.json` is authoritative; its semantic commentary can be annotated.
Mechanical checks are recomputed on approval and cannot be bypassed by editing audit flags.
Python lists each follow-up question with no approved answer, or whose answers the report
doesn't cite, among the limitations.
Approval exports report.md, sources.md, the evidence view, and usage.json.

## Verify

Fix mechanical failures by rerunning the relevant earlier stage. Inspect semantic warnings
before approving. Approval is a human judgment, not a guarantee of factual accuracy.

For structured-v1 reports, Python also verifies required section order and citations on
main-claim, supporting, disagreement, and conclusion paragraphs. References and Evidence
trail are generated from approved metadata, not model-authored bibliography. Export also
writes traceability.json with narrative-paragraph, evidence, and source mappings. A fully
structured report with exact quotations can still have unsupported interpretations: flag
those in semantic review and retain them as visible warnings for the human reviewer.
