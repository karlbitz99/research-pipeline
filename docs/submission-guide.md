# Submission and rehearsal guide

Prepared for a repository-and-README handoff on 1 December 2026. The README is the
entry point; no slide deck, PDF overview, or hosted website is required for this handoff.

## Current evidence

The saved walkthrough `2026-11-25-739b3487b5` was resumed on 30 November. Six review gates
completed, with changes at Scope and Evidence. The first subquestion now explicitly asks
which responsibilities belong to ICM and which capabilities LangGraph adds. Evidence E1
was refined to identify its teaching note as the source. Its exact excerpt and source
identifiers were preserved, and the revised claim reached the draft. Mechanical checks passed.

These edits and approvals were performed by assistant automation. The project owner's
independent rehearsal, personal reflections, and live quality assessment remain separate.

## Five-minute demonstration

1. Explain: "ICM organizes the context and editable files; LangGraph runs the stages,
   saves progress, and pauses for review. This is a hybrid implementation."
2. Open the architecture example report. Follow E1 to its evidence record and source
   segment. Identify the fixture banner and explain why this is not fresh research.
3. Open the example's `reviews/1-0-01_scope/01_scope/plan.json` and current plan. Explain
   that the snapshot preserves the approved version; the manifest's before/after hashes
   record the change from generation to approval.
4. Replay the example with `python scripts/replay_example.py architecture` through uv.
   Show the byte-identical result and zero external calls.
5. Start a new `research demo` without auto-approval. Show the Scope pause and the exact
   JSON handoff a reviewer can edit. Advance one stage with `research review RUN_ID --approve`.
6. Show the limitations and live status. If live validation has not succeeded, say that
   the adapters are implemented and mocked tests pass, but real services remain unverified.

## Explain these concepts in your own words

| Prompt | Key point to understand |
| --- | --- |
| What is a node, edge, and state? | A processing function, a permitted transition, and small shared control values |
| Why separate generation from review? | Resuming an interrupted node restarts it; a separate node avoids repeating completed generation |
| What are ICM's five layers? | Identity, routing, stage contract, stable references, and per-run working artifacts |
| Why not six autonomous agents? | Different stage context can give one configured model different roles; most routing is explicit |
| What is the agentic behavior? | A bounded model-proposed follow-up search, reviewed and constrained by the graph and budgets |
| What does a citation check prove? | The evidence ID exists and the excerpt occurs in the approved extracted segment, not that the interpretation is true |
| What makes replay different from a new live run? | Replay uses saved responses and reviews; a new model call can produce different output |
| Why no Graphify requirement? | ICM fulfills the assignment's alternative; Markdown is also Obsidian-compatible |

## Actions that require the project owner

- Configure account credentials and available inference credits/search quota if real API
  validation is required. Run one question with public or authorized sources and review it.
- Read three original passages and decide whether their associated claims are warranted.
- Rehearse the explanation above and add genuine observations to the learning journal.
- Confirm the repository destination and submit the link through the mentor's required channel.

No result in this repository should be described as a completed live research evaluation
unless an actual successful live run is recorded. Any remaining gap should be stated
explicitly in the handoff instead of replaced with the synthetic example.
