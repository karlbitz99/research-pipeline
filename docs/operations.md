# Running, reviewing, and recovering work

All commands run from the project root. `RESEARCH_WORKSPACE` can point to this root
if you launch the installed CLI elsewhere. Supported operating systems are macOS and
Linux; the per-run file lock uses `fcntl`.

## Command reference

On a fresh clone, `./scripts/start.sh` installs everything, checks it with an offline demo,
and starts the dashboard; `./scripts/start.sh --no-start` stops after the check. The
commands below assume that setup.

```sh
uv run --no-editable research demo
uv run --no-editable research demo --topic urban-trees --auto-approve
uv run --no-editable research run "YOUR QUESTION" --mode live --input /path/to/paper.pdf
uv run --no-editable research status RUN_ID
uv run --no-editable research review RUN_ID
uv run --no-editable research review RUN_ID --approve  # at Evidence, also runs suggested searches once
uv run --no-editable research review RUN_ID --approve --auto-approve
uv run --no-editable research review RUN_ID --approve --find-more
uv run --no-editable research review RUN_ID --approve --accept-limited "Reason for narrower coverage"
uv run --no-editable research upgrade RUN_ID --input /path/to/source.md
uv run --no-editable research review RUN_ID --retry
uv run --no-editable research rerun RUN_ID --from 04
uv run --no-editable research replay RUN_ID
```

`review` without approval displays the current edit surfaces. `--auto-approve` explicitly
skips manual pauses for subsequent stages; it does not bypass mechanical validation.
Default behavior pauses after every stage. Prefer manual gates while learning.
Automatic mode also stops at insufficient Read coverage. A bounded source-recovery
round, an added document, or explicit limited-coverage approval is required; no readable
text blocks Evidence. Use `--env-file .env` with live commands when keys are saved there.
See the [source guardrail walkthrough](source-guardrails.md) for the budget policy.

## Artifacts

Each run contains the snapshotted brief and inputs, six stage directories, SQLite
checkpoints, frozen instruction bundles, request recordings, and review snapshots.
Completed runs add `report.md`, `sources.md`, and `usage.json`.
New runs also have `03_read/coverage.json`, a reviewed handoff containing the usable-source
assessment and any explicit reason for accepting limited coverage.

The report links to evidence records, which name the source and segment and link to
normalized text. The source library links to the original URL or snapshotted local file.
The manifest records settings, versions, requests, status, history, and integration
verification. A completed run means the workflow completed and was approved; use the
audit and rubric to assess whether its research is useful.

Reports and handoffs are plain Markdown and JSON with relative links, so any text editor or
Markdown viewer can follow the trail.

## Editing and rerunning

Edit the authoritative file printed at the current gate. Companion views regenerate on
approval. Do not edit a previously approved file and then continue downstream; the hash
check will tell you to rerun from that earlier stage. The next generation archives its
dependent outputs and clears obsolete final exports.

```sh
uv run --no-editable research rerun RUN_ID --from 05
```

A rerun uses current workspace instructions. Requests identical to saved successful
requests can reuse responses without consuming more budget. The scripted fixture model
does not respond intelligently to changed instructions; inspect the new prompt bundle
or use live mode to evaluate language changes.

Limits are cumulative across generations. Increase them explicitly when necessary:

```sh
uv run --no-editable research rerun RUN_ID --from 04 --max-model-calls 24
```

Rerun regenerates its starting stage. To revise an already completed draft manually,
rerun stage 05, edit the newly produced draft at its gate, then approve it.

### Reply budget

`--max-output-tokens` (default 4,000 for `run`) is the output-token budget for one model
reply, sized for three research questions. Research questions are the approved Scope's
subquestions plus the follow-up questions F1, F2… that a follow-up search numbers. At
Evidence and Draft, each question beyond three adds a third of that budget, rounded up: five
questions give 4,000 × 5 / 3 = 6,667. Scope and Verify keep the set budget. Growth stops at
`--output-token-ceiling` (default 8,000, at most 16,000). Set the ceiling equal to
`--max-output-tokens` to turn growth off. A ceiling lower than the per-reply budget is
refused. You pay only for the tokens a model writes, not for unused budget.

The budget is worked out when the stage calls the model, from files you have already approved,
so follow-up questions count from the round that numbers them, and replay sends the same
budget. At an Evidence or Draft gate, `review RUN_ID` prints the stage's budget. Raise either
value on a rerun:

```sh
uv run --no-editable research rerun RUN_ID --from 05 --max-output-tokens 6000 --output-token-ceiling 12000
```

Runs made before schema 7 use a saved runtime that sends `--max-output-tokens` at every stage.
For those, raise `--max-output-tokens`; `--output-token-ceiling` is refused.

## Replay

Replay requires a completed source run. It creates a separate run using saved responses,
frozen instructions, budget transcripts, and reviewed edits. It never constructs a live
client. A recording or snapshot integrity failure stops the run. Do not edit recordings
to force success. Replay runs are frozen; rerun their original demo/live run for changes.

Actual request counters remain zero in replay. `cache_hits` counts saved response uses;
`replay_budget` reproduces original quota decisions. Replaying a final rerun generation
copies its approved upstream outputs and re-executes from that generation's entry stage.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Missing API credentials | Save keys with `scripts/configure_keys.py` and add `--env-file .env` to the command, or use `demo` |
| HF model/provider/schema failure | Check inference permissions, credits, model availability, and JSON-schema support; select an explicit supported pair |
| Rate limit or temporary outage | Wait for account availability, then `review RUN_ID --retry`; attempts remain counted |
| Model output remains malformed | Inspect saved responses; improve the stage contract and rerun that stage |
| Reply cut off at its output-token budget | The saved reply used the whole budget and is incomplete JSON. Rerun the stage with a larger `--max-output-tokens`, or a higher `--output-token-ceiling` at Evidence or Draft |
| Complete replies rejected after two attempts | The replies fit the budget, so more tokens won't help. Read the reason: a Draft that must cite a reviewer pick or an answered follow-up needs usable evidence for it. Fix that at Evidence (`rerun --from 04`): quote the pick, or release it with a reason if nothing in it is usable, then retry |
| Source HTTP error or blocked download | Inspect the source note; choose an accessible source and rerun discovery |
| Access denied (403) | New guarded Read tries reserves without repeated automatic retries. Add an accessible document or request bounded recovery. |
| Sparse Read coverage | Use `--find-more`, `upgrade --input`, or `--accept-limited "reason"`; no readable text cannot proceed. |
| Version-pinned legacy run | Resume/replay with its bundled trusted runtime, or use `upgrade RUN_ID` to create a guarded copy with inherited Scope. |
| No extractable PDF text | Supply a text-based PDF or manually prepared Markdown; OCR is outside this release |
| Context exceeds its character limit | Reduce source selection or input scope; the application does not silently truncate the prompt |
| Source text that must be included does not fit | Remove IDs from `pinned_segments` in `03_read/sources.json`, or use fewer sources |
| Source text seems incomplete | Open the source's text at the Read gate. In the dashboard choose **Add to Evidence** on a segment marked "left out"; from the terminal, add its ID to that source's `pinned_segments` in `03_read/sources.json` |
| A short but genuine page is not counted | Accept limited coverage with a reason, or start the run with a lower `--min-source-prose` |
| Source marked "doesn't match its title" (`quality: off_topic`) | Read saved something other than the document the search found, often the site's home page or a page that links to a PDF. Download the real document and add it with `upgrade RUN_ID --input` (dashboard: **Add PDF or Markdown**), or paste its text into `03_read/texts/ID.md` keeping the segment markers. If it is a pick, Evidence need not quote it |
| Evidence lists a pick in `released_picks` | The model found nothing in that pick's saved text that bears on the question. Approving accepts it and the Draft need not cite it. To keep the pick, remove the entry and add a quote from it (dashboard: untick it under **Your picks with nothing usable**) |
| Evidence approval says a pick "has no quote" | Each pick with on-topic text needs a quote, or a `released_picks` entry with a reason saying why nothing in it is usable |
| Evidence approval says an item "says nothing relevant was found" | A non-answer is a gap, not evidence, and can't answer a follow-up. Remove the item and add the gap; release the pick if it was that pick's only quote |
| Draft rejected with "put citations only in evidence_ids" | The reply wrote `[E1]` into its prose. The retry restates the rule; if both attempts fail, `review RUN_ID --retry` or rerun from 05 |
| Excerpt does not match | In the dashboard, compare the cited segment and edit the Evidence handoff. Remove unsupported items and record gaps. For an already failed review, use Reopen Evidence review; it makes no external calls. |
| Unknown citation in the draft | Rerun stage 05 and fix the marker at its review gate |
| Request limit exhausted | Raise the cumulative limit explicitly with `rerun`, or accept the documented gap |
| Approved files changed | Rerun from the changed stage and review its new outputs |
| Another command holds the lock | Let it finish; operating-system locks release when the process exits |
| Module not found after editable installation | Use `uv sync --locked --no-editable` and `uv run --no-editable ...`; hidden `.pth` files can disable editable imports on macOS |

After changing Python source, rebuild the local wheel with:

```sh
uv sync --locked --no-editable --reinstall-package icm-research-pipeline
```

## Sharing

Run directories are ignored by Git because they contain source documents and full prompts.
Share the code, fixtures, lockfile, and documentation for a no-key demonstration. Share a
specific run directory only after reviewing its source permissions and private content.
It contains everything needed for replay except the program and pinned environment.
No publishing, hosted tracing service, or remote deployment is configured by this project.
