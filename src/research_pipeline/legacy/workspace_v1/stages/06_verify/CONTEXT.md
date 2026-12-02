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

## Outputs

`06_verify/audit.json` is authoritative; its semantic commentary can be annotated.
Mechanical checks are recomputed on approval and cannot be bypassed by editing audit flags.
Approval exports report.md, sources.md, the evidence view, and usage.json.

## Verify

Fix mechanical failures by rerunning the relevant earlier stage. Inspect semantic warnings
before approving. Approval is a human judgment, not a guarantee of factual accuracy.
