# Evaluation rubric and evidence of quality

Score a reviewed report from 0 (missing), 1 (partial), or 2 (strong) on each dimension.
The score supports discussion; it is not an automatic correctness guarantee.

| Dimension | A score of 2 requires |
| --- | --- |
| Question fit | Findings answer the approved subquestions for the intended audience |
| Source quality | Appropriate primary sources, with methods and scope considered |
| Evidence fidelity | Exact excerpts and warranted claim interpretations |
| Citation coverage | Substantive findings can be traced to supporting evidence |
| Uncertainty | Inferences, disagreement, omissions, and missing evidence are explicit |
| Human control | A reviewer can inspect, correct, and resume each meaningful handoff |
| Reproducibility | Saved responses and reviewed edits reproduce the report |
| Operational behavior | Failures and limits are visible, bounded, and recoverable |

## What automated checks establish

Tests establish graph behavior, file authority, snapshot handling, request accounting,
mechanical citation validation, parsing failure behavior, and network boundaries under
controlled conditions. They do not establish real-world source completeness, resistance
to every prompt injection, model reasoning quality, or live API availability.

The semantic review uses the same configured model as drafting. It is a second pass,
not an independent expert. A source excerpt can be real while the claim overstates it.
For important findings, read the original source and assess methods, relevance, and scope.

## Suggested live evaluation

Use the architecture question and the urban-tree question with real sources. For each,
save the brief, settings, report, audit, reviewer edits, and a completed rubric. Track:

- Which subquestions have supported findings and which remain open.
- Broken citations, unsupported interpretations, and misleading certainty found by a human.
- Time spent reviewing and correcting each stage.
- Request/token counts, failures, omissions, and account-reported cost.
- Whether a new reviewer can trace three findings to source passages without explanation.

If comparing with a simpler workflow, hold the question, sources, model, and review
criteria constant. Record input size and reviewer time. Several repetitions are needed
before drawing conclusions from nondeterministic model output. The project contains no
measured claim that the hybrid outperforms filesystem-only ICM or a single prompt.

## Argument and traceability review

For a final report, also assess these criteria on the rubric's existing scale:

- Main claim: answers the question with a scope and certainty justified by the evidence.
- Supporting paragraphs: each has a focused point, nearby citations, and an explanation
  connecting evidence to the point, with attribution and relevant caveats.
- Conclusion: follows from the body and introduces no new unsupported facts.
- References: identify actual source titles, URLs, and known dates without invented metadata.
- Traceability: each citation reaches an approved evidence record, exact excerpt, source
  snapshot, and page/normalized segment; multiple records from one source are recognized.

Heading-presence and excerpt-matching checks help locate review work. They do not score
argument quality, independence, or truth automatically. See [the report guide](report-quality.md).
