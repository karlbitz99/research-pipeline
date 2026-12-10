# Saved examples: synthetic data, reproducible execution

These are completed **offline fixture runs**, not fresh research. Architecture sources
are authored teaching notes; urban-tree observations are fictional. No API keys or
user-uploaded documents are included. The raw files contain only those synthetic sources.

Both examples were regenerated on **2 December 2026** with the **schema-4** runtime and
`structured-v1` reports. New runs now use schema 9; these examples replay through the bundled
schema-4 runtime in `src/research_pipeline/legacy/v4`. Source content and source dates remain synthetic fixture metadata.

| Example | Saved run | What it demonstrates |
| --- | --- | --- |
| [Architecture report](architecture/report.md) | `2026-12-02-a927bd78ea` | Six review gates, with edits at Scope and Evidence carried into the report |
| [Urban-tree report](urban-trees/report.md) | `2026-12-02-991368af17` | Automatic progression through the same six gates, with fictional findings and inference/conflict labels |

The reviews and edits in these examples were scripted to demonstrate the interface. No person
reviewed them as research.

The architecture Scope edit distinguishes ICM's responsibilities from LangGraph's. Evidence
E1 attributes its claim to the authored teaching note while retaining the exact quotation,
source ID, and segment ID. The approved wording appears in the draft and final report.

Each refreshed example includes a main claim, supporting analysis, conclusion, references,
and evidence trail, plus `03_read/coverage.json`, `04_evidence/passages.json`,
`05_draft/composition.json`, and `traceability.json`. The audit retains its warning that
semantic quality and live integrations have not been evaluated by this scripted run.
See the [refresh verification record](../docs/history/walkthrough-refresh-validation.json).

Run a saved example with the original Python version and locked dependencies:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
```

Replay constructs a new run under `runs/`, checks code and environment compatibility,
reapplies the saved reviews, and requires exact cached responses. It never contacts a
live API. The helper checks that the resulting report matches byte-for-byte and that
external request usage is zero. A mismatch stops with an explanation.

The examples include prompts, responses, authoritative handoffs, evidence, audits,
review snapshots, content hashes, and dependency information. SQLite checkpoint files
are omitted; replay creates new checkpoints rather than copying machine-specific state.
Review snapshots preserve the exact reviewed bytes, including links relative to the original
stage directory. Use `report.md` or the active stage files to navigate the evidence trail.

## Refresh after runtime improvements

Generate new demo runs with the current runtime, then replace both saved examples with:

```sh
uv run --python 3.11.8 --no-editable python scripts/check_submission.py --publish-examples
```

This runs tests and lint, generates both topics with automatic approval, checks replay,
and replaces `examples/architecture/` and `examples/urban-trees/` with synthetic artifacts.
To retain a review-edit demonstration, first complete a guided architecture demo with your
edits, then add `--architecture-run RUN_ID` to that command. The reviewed run must use
the `architecture` fixture and contain no local input documents. Replaying an existing
example continues to use its recorded runtime and reviews.
