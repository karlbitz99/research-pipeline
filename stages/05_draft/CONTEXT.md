# Draft — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Report and uncertainty standards |
| working | brief.json | Audience |
| working | 01_scope/plan.json | Question and scope |
| working | 04_evidence/evidence.json | Approved findings and gaps |
| working | 04_evidence/follow_ups.json | Follow-up questions the relay searched again for |
| mechanical | 03_read/sources.json | Python supplies bibliographic metadata |

## Process

Return ReportComposition fields: title, main_claim, supporting_paragraphs (heading, text,
evidence_ids), conclusion, disagreements, and limitations. All narrative fields are plain
prose. Put citations in evidence_ids, never in text. Do not generate Markdown, references,
source URLs, authors, dates, quotations, or an evidence appendix: Python generates them.

State a qualified answer to the question. Each supporting paragraph develops a focused
point and explains how its cited evidence supports it. Every main claim, supporting
paragraph, conclusion, and disagreement must identify supporting evidence. Preserve the
difference between supported evidence, inference, and conflict. Attribute company and
institutional self-reports. Distinguish ongoing research from demonstrated outcomes and
invention priority. Missing independent confirmation is a limitation, not a disagreement.
The conclusion synthesizes the answer and its limits without introducing new facts.
Use only approved evidence and expose remaining gaps; do not fill them with model memory.
An evidence item's `title` is a short summary of what its quote shows, written at Evidence;
base the prose on the item's claim and quotation, not on the title alone.
Cite at least one evidence item from each source the reviewer picked; the task names them.
A pick released at Evidence (`released_picks`) or found off topic at Read need not be cited.
An evidence item's `answers` lists the follow-up questions (follow_ups.json) it answers. For
each follow-up question with approved answers, cite at least one of them where the report
addresses it; the task names them.

## Outputs

`05_draft/draft.md` is the authoritative, editable prose handoff. Keep individual [E1]
citation markers and the required section headings. Python regenerates the Follow-up questions,
References, and Evidence trail region beginning at `<!-- report-provenance:start -->` from approved
records on approval and export; edit the narrative above it. `composition.json` records
the original model response and is not authoritative after human edits.

## Verify

Python requires Main claim, Supporting analysis, Disagreements, Limitations and open
questions, and Conclusion, with citations on every claim/support/conclusion paragraph. A
rejected reply is retried once; the retry names the problems and restates that evidence IDs go
only in evidence_ids, never in the text.
Unknown IDs and mismatched excerpts block approval. The generated Follow-up questions section
shows, for each follow-up, the sources found for it, its answers, and the sections citing them.
It and the Evidence trail name each record as "E3 — title". Bibliography and source trail are
assembled from saved metadata, with PDF pages or normalized segment labels. Human and
model review still assess whether the evidence supports the actual wording.
