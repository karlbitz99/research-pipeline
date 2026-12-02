# Evidence — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Citation and inference rules |
| working | 01_scope/plan.json | Research subquestions |
| working | 03_read/documents.json | Approved, selected source segments |
| working | 03_read/coverage.json | Approved source coverage, limitations, and review decision |

## Process

Extract evidence and assess question coverage. Use exact short excerpts with existing
source and segment IDs. Distinguish supported findings, inference, and conflict. Identify
gaps; propose up to two targeted follow-up queries if more sources would help.

Keep the response compact: select at most six distinct, useful evidence items rather
than cataloguing every name or invention. Prefer coverage across the supplied sources.
Keep each claim and explanation short. Copy a contiguous excerpt of at most 240 characters
from one existing segment; never abbreviate a quotation with invented ellipses or join
separate passages. Use the exact provided source and segment IDs. Distinguish an invention
made in a place from an inventor merely born, educated, or employed there. Record coverage
omissions in gaps instead of implying that this small evidence set exhausts the topic.

## Outputs

`04_evidence/evidence.json` is authoritative. `evidence.md` is a generated inspection view.
One follow-up loop is available if source and search budgets have room. Gaps remain visible
even when limits prevent another pass.

## Verify

Exact excerpt matching is mandatory. A matching excerpt does not prove the claim follows
from it; inspect inference and scope yourself before approval.
