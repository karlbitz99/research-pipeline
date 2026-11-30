# Saved examples: synthetic data, reproducible execution

These are completed **offline fixture runs**, not fresh research. Architecture sources
are authored teaching notes; urban-tree observations are fictional. No API keys or
user-uploaded documents are included. The raw files contain only those synthetic sources.

| Example | What it demonstrates |
| --- | --- |
| [Architecture report](architecture/report.md) | The architecture workflow and its review snapshots; the manifest identifies edited gates |
| [Urban-tree report](urban-trees/report.md) | The same workflow on a second topic, with inference/conflict labels |

The submitted examples were prepared through assistant automation. Their review snapshots
demonstrate the interface; they do not document an independent rehearsal by the project owner.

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
