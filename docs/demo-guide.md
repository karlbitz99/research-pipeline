# Demo guide

How to prepare and give a five-minute demonstration of Research Relay from a fresh checkout.
For a longer tour, see the [walkthrough](walkthrough.md). For current test counts and live
run status, see [Project status](../README.md#project-status) and the
[validation record](validation.md). Known weaknesses are under
[What to trust](../README.md#what-to-trust), and planned fixes are in the [roadmap](roadmap.md).

## The saved examples

Two examples ship in [`examples/`](../examples/README.md), and both use scripted, synthetic
sources:

- **Architecture** (`2026-12-02-a927bd78ea`) completed all six review gates, with edits at
  Scope and Evidence. Its first subquestion asks which responsibilities belong to ICM and
  which capabilities LangGraph adds. Evidence E1 was refined to name its teaching note as
  the source. Its exact excerpt and source identifiers were kept, and the revised claim
  reached the draft and the final report.
- **Urban trees** (`2026-12-02-991368af17`) completed with automatic approval and no edits.

Both include coverage, passage selection, structured composition, and `traceability.json`.
Both audits keep the scripted-review warning. The edits and approvals in these examples were
scripted, not made by a person reviewing real research.

## Five-minute demonstration

Prepare from the repository root before you start:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python scripts/check_submission.py
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
uv run --no-editable python dashboard/server.py
```

`check_submission.py` tests new demo runs, and the next two commands check the saved
examples. All of them run offline once dependencies are installed, and none needs API keys.
Keep the server terminal open and visit **http://127.0.0.1:8765**. If a dashboard is already
running, reuse it, or stop it with **Ctrl+C** before starting another on the same port.

1. Explain: "ICM organizes the context and editable files; LangGraph runs the stages, saves
   progress, and pauses for review. This is a hybrid implementation."
2. Open the architecture example report. Follow E1 to its evidence record and source
   segment. Show the main claim, supporting analysis, conclusion, references, and evidence
   trail. Open `traceability.json` to follow the saved paragraph-to-evidence mappings.
   Point out the fixture banner and explain why this is not fresh research.
3. Open the example's `reviews/1-0-01_scope/01_scope/plan.json` and the current plan.
   Explain that the snapshot keeps the approved version, and the manifest's before and
   after hashes record the change from generation to approval.
4. Show the architecture replay's **Report: byte-identical to the saved example** and
   **External requests: 0** lines from the preparation commands.
5. In the dashboard, choose **Try demo** and show the Scope pause. Choose **Edit handoff**
   to show the form, then **Edit as JSON** for the exact file. Choose **Cancel edit**, then
   **Approve & pass baton**. Watch the Scope runner hand off to Discover, and follow the
   scroll to its review. **Approve & finish** is the last action, at Verify. The command-line
   equivalents are `uv run --no-editable research demo` and
   `uv run --no-editable research review RUN_ID --approve`.
6. Show the limits and live status. Live runs work, but research quality has not been
   measured, and the current runtime (schema 9) has not had a live run yet. Give one concrete example: an exact match in saved source text doesn't show
   that a quote supports the claim. Citations are per paragraph, and the same model drafts
   and reviews. Human review is on by default; automatic mode skips most review pauses but
   still stops when source coverage is too thin.

## Questions to be ready for

| Question | Key point |
| --- | --- |
| What is a node, edge, and state? | A processing function, a permitted transition, and small shared control values |
| Why separate generation from review? | Resuming an interrupted node restarts it; a separate node avoids repeating finished generation |
| What are ICM's five layers? | Identity, routing, stage contract, stable references, and per-run working files |
| Why not six autonomous agents? | Different stage context can give one model different roles; most routing is explicit |
| What is the agentic behavior? | A bounded, model-proposed follow-up search, limited by the graph and budgets. In a guided dashboard run the reviewer starts it with **Search again first** |
| What does a citation check prove? | The evidence ID exists and the excerpt occurs in the approved extracted segment, not that the interpretation is true |
| How is replay different from a new live run? | Replay uses saved responses and reviews; a new model call can give different output |
| Why no vector database? | BM25 word ranking keeps passage selection inspectable. It misses passages that make the point in other words, so Read shows what was left out and lets you add it |

## Before you share results

- Pick a finished live run to discuss and check its report yourself. Compare every claim with
  its quote before presenting it as a result.
- Read three original passages and decide whether their claims are warranted.
- Keep a separate backup of `runs/`. Git ignores it, so a remote repository won't include it.

A finished live run shows that the workflow completed, not that its answer is right. Don't
call one an evaluation until someone has checked its claims against its sources. If a gap
remains, say so, rather than showing the synthetic example in its place.
