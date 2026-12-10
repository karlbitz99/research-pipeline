# Validation record

What has been checked, and what that does and doesn't show. Earlier checks, from 23 November to
2 December 2026, are in the [validation log](history/validation-log.md).

## Current state, 10 December 2026

Schema 9 runtime, Python 3.11.8, locked packages.

| Check | Result |
| --- | --- |
| Python tests | 331 passed |
| Dashboard progress tests (Node) | 30 passed; the Python tests run them when Node is installed |
| Ruff | Passed |
| Full offline check (`scripts/check_submission.py`) | Passed: tests, lint, and both demos completed and replayed byte for byte, with no external requests |
| Published examples | Both replay byte for byte through the bundled schema-4 runtime, with no external requests |
| Live runs | 10 finished, on schemas 2 to 6. None yet on schemas 7 to 9 |
| iPhone app | Both demos match the desktop byte for byte; see [what has been verified](ios-internals.md#what-has-been-verified) |

## The two closely reviewed live runs

Two schema-4 live runs from 2 December have a recorded review. Both stayed within their limits,
included one Evidence follow-up, and ended with no mechanical citation errors:

| Run | Model requests (max 8) | Searches (max 5) | Downloads (max 8) | Approvals | Approvals with edits |
| --- | --- | --- | --- | --- | --- |
| First | 5 | 5 | 5 | 9 | 8 |
| Second | 5 | 5 | 8 | 9 | 0 |

What the reviewer had to fix in the first run became the list of
[fixes from a reviewed live run](roadmap.md#fixes-from-a-reviewed-live-run) in the roadmap.

## What this does not show

- **Research quality.** It has not been measured. Passing the mechanical checks means the quotes
  exist in the sources, not that the claims follow from them.
- **The second run's accuracy.** It was approved without edits, and nobody has independently
  checked its report.
- **The current runtime with live services.** What schemas 7 to 9 added (the growing reply
  budget, off-topic detection, and evidence titles) is tested only against mocked services.
- **Some dashboard states in real use.** The backward baton trip, a failed stage, reduced
  motion, and live timing were checked with altered page data or a forced setting. Screen
  readers were not tested.

## Repeat the checks

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python scripts/check_submission.py
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
```

None of these needs keys or makes paid calls. The first install downloads packages from PyPI
unless they are cached. The full offline check writes `.checks/submission.json`, which Git
ignores, and adds demo and replay runs to `runs/`. The saved examples and how they were made are
described in [examples/README.md](../examples/README.md).
