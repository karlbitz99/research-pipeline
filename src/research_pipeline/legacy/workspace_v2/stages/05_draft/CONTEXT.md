# Draft — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Report and uncertainty standards |
| working | brief.json | Audience |
| working | 01_scope/plan.json | Question and scope |
| working | 04_evidence/evidence.json | Approved findings and gaps |
| working | 03_read/sources.json | Bibliographic metadata only; snippets and unavailable sources are not evidence |

## Process

Synthesize only the approved evidence. Use the required report sections and [E1] citation
markers. Clearly label inference and conflict. Do not fill evidence gaps with model memory.

Use real Markdown line breaks and blank lines between headings and paragraphs. Include
the task's required sections plus an explicit `## Main claim`, `## Conclusion`, and
`## References`. State a qualified answer to the question in the main claim. Develop it
through supporting paragraphs: each paragraph states a focused point, cites the approved
evidence that supports it, explains the connection, and names material limitations. Place
individual [E1] citations next to factual claims, including in the main claim and conclusion;
do not use [E1-E6] ranges or cite an unresolved question as though it were a finding.

The conclusion synthesizes the supported answer and its limits without introducing new
facts. Missing independent confirmation is a limitation, not by itself a disagreement.
Reserve disagreements for actual conflicting evidence. Attribute institutional/company
self-reports and distinguish research in progress from demonstrated outcomes or invention
priority. Include consistent source references with titles, original URLs, source IDs,
and recorded retrieval dates. Do not invent authors or publication dates. Map each cited
evidence ID to its source and exact segment/page; every reference must support a cited item.

## Outputs

`05_draft/draft.md` is authoritative and editable. Leave evidence markers intact.

## Verify

Review relevance, audience, overstated certainty, citation placement, and omitted gaps.
Check that the main claim, supporting paragraphs, conclusion, and references are visible,
and that a reader can trace each factual claim to its evidence record and source passage.
