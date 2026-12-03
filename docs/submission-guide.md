# Submission and rehearsal guide

Prepared for a repository-and-README handoff, and updated on 2 December 2026. The README is
the entry point. This guide assumes no slide deck, PDF overview, or hosted website is needed;
check that against the original assignment.

## Current evidence

- The dashboard is now called **Research Relay**. The command and package names are unchanged.
- The latest recorded checks passed 172 pytest checks and 25 Node dashboard progress checks.
  Both published examples were refreshed with schema 4 on 2 December and replay byte for
  byte under Python 3.11.8, including their structured reports and traceability. See the
  [validation record](validation.md); the repeatable commands are below.
- Five local live runs have finished, two on the current version (schema 4). In the first,
  8 of 9 approvals recorded handoff edits; in the second, none did. No independent accuracy
  check of the second report is recorded. These private runs are not included in the repository.
- Known weaknesses and planned fixes are in the [core fixes plan](core-fixes-plan.md).

### The saved walkthrough

The saved architecture walkthrough is now `2026-12-02-a927bd78ea`, regenerated on 2 December
with the current runtime. Six review gates completed, with changes at Scope and Evidence.
The first subquestion explicitly asks
which responsibilities belong to ICM and which capabilities LangGraph adds. Evidence E1
was refined to identify its teaching note as the source. Its exact excerpt and source
identifiers were preserved, and the revised claim reached the draft and final report.
The urban-tree walkthrough, `2026-12-02-991368af17`, completed with automatic approval and
no handoff edits. Both include coverage, passage selection, structured composition, and
`traceability.json`; both audits retain the scripted-review warning. Mechanical checks passed.

These edits and approvals were performed by assistant automation. The project owner's
independent rehearsal, personal reflections, and live quality assessment remain separate.

## Five-minute demonstration

Prepare from the repository root before the meeting:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python scripts/check_submission.py
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
uv run --no-editable python dashboard/server.py
```

The submission check tests new demo runs; the next two commands check the published
examples. All run offline after dependencies are installed and need no API keys.
Keep the server terminal open and visit **http://127.0.0.1:8765**. If a dashboard is
already running, reuse it; stop it with **Ctrl+C** before starting another on the same port.

1. Explain: "ICM organizes the context and editable files; LangGraph runs the stages,
   saves progress, and pauses for review. This is a hybrid implementation."
2. Open the architecture example report. Follow E1 to its evidence record and source
   segment. Show the main claim, supporting analysis, conclusion, references, and evidence
   trail. Open `traceability.json` to follow the saved paragraph-to-evidence mappings.
   Identify the fixture banner and explain why this is not fresh research.
3. Open the example's `reviews/1-0-01_scope/01_scope/plan.json` and current plan. Explain
   that the snapshot preserves the approved version; the manifest's before/after hashes
   record the change from generation to approval.
4. Show the architecture replay's **Report: byte-identical to the saved example** and
   **External requests: 0** output from the preparation commands.
5. Open the Research Relay dashboard and choose **Try demo**. Show the Scope pause. Choose
   **Edit handoff** to show the form, then **Edit as JSON** for the exact file. Choose
   **Cancel edit**, then **Approve & pass baton**. Watch the baton move to Discover and follow
   the scroll to its review. **Approve & finish** is the final Verify action. The CLI equivalents are `uv run --no-editable research demo` and
   `uv run --no-editable research review RUN_ID --approve`.
6. Show the limitations and live status. Say that live runs work and have finished, and that
   research quality has not been measured. Give one concrete example: an exact match in saved
   source text does not establish that a quote supports the claim. Current citations are per
   paragraph, and the same model drafts and reviews. Human review is enabled by default;
   automatic mode skips most review pauses but still stops for insufficient source coverage.

## Explain these concepts in your own words

| Prompt | Key point to understand |
| --- | --- |
| What is a node, edge, and state? | A processing function, a permitted transition, and small shared control values |
| Why separate generation from review? | Resuming an interrupted node restarts it; a separate node avoids repeating completed generation |
| What are ICM's five layers? | Identity, routing, stage contract, stable references, and per-run working artifacts |
| Why not six autonomous agents? | Different stage context can give one configured model different roles; most routing is explicit |
| What is the agentic behavior? | A bounded model-proposed follow-up search, constrained by the graph and budgets. In a guided dashboard run the reviewer starts it with **Search again first** |
| What does a citation check prove? | The evidence ID exists and the excerpt occurs in the approved extracted segment, not that the interpretation is true |
| What makes replay different from a new live run? | Replay uses saved responses and reviews; a new model call can produce different output |
| Which context method is implemented? | ICM; reports are Markdown and can open in Obsidian. Graphify is not implemented. Check the original assignment's allowed choices |

## Actions that require the project owner

- Choose a finished live run to discuss, and check its report yourself. Compare every claim
  with its quote before presenting it as a result.
- Read three original passages and decide whether their associated claims are warranted.
- Rehearse the explanation above and add genuine observations to the learning journal.
- Compare the project with the mentor's original assignment, line by line. The README's
  assignment table comes from the project's own notes.
- Commit the final reviewed changes if sharing a repository link, choose the repository
  destination, and send it through the mentor's required channel. `git remote -v` shows the
  configured destination; none was configured at this check on 2 December.
- Keep a separate backup of `runs/`. Git ignores it, so a remote repository won't include it.

A finished live run shows that the workflow completed, not that its answer is right. Don't
describe one as an evaluation until someone has checked its claims against its sources. State
any remaining gap in the handoff instead of replacing it with the synthetic example.
