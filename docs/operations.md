# Running, reviewing, and recovering work

All commands run from the project root. `RESEARCH_WORKSPACE` can point to this root
if you launch the installed CLI elsewhere. Supported operating systems are macOS and
Linux; the per-run file lock uses `fcntl`.

## Command reference

```sh
uv run --no-editable research demo
uv run --no-editable research demo --topic urban-trees --auto-approve
uv run --no-editable research run "YOUR QUESTION" --mode live --input /path/to/paper.pdf
uv run --no-editable research status RUN_ID
uv run --no-editable research review RUN_ID
uv run --no-editable research review RUN_ID --approve
uv run --no-editable research review RUN_ID --approve --auto-approve
uv run --no-editable research review RUN_ID --retry
uv run --no-editable research rerun RUN_ID --from 04
uv run --no-editable research replay RUN_ID
```

`review` without approval displays the current edit surfaces. `--auto-approve` explicitly
skips manual pauses for subsequent stages; it does not bypass mechanical validation.
Default behavior pauses after every stage. Prefer manual gates while learning.

## Artifacts

Each run contains the snapshotted brief and inputs, six stage directories, SQLite
checkpoints, frozen instruction bundles, request recordings, and review snapshots.
Completed runs add `report.md`, `sources.md`, and `usage.json`.

The report links to evidence records, which name the source and segment and link to
normalized text. The source library links to the original URL or snapshotted local file.
The manifest records settings, versions, requests, status, history, and integration
verification. A completed run means the workflow completed and was approved; use the
audit and rubric to assess whether its research is useful.

Open the project folder as an [Obsidian vault](https://help.obsidian.md/Files+and+folders/Manage+vaults),
or open any Markdown file in a text editor. Standard relative Markdown links work without
plugins. Obsidian is optional. A directory tree is also sufficient to inspect everything.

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
| Missing API credentials | Export the two variables in the same terminal, or use `demo` |
| HF model/provider/schema failure | Check inference permissions, credits, model availability, and JSON-schema support; select an explicit supported pair |
| Rate limit or temporary outage | Wait for account availability, then `review RUN_ID --retry`; attempts remain counted |
| Model output remains malformed | Inspect saved responses; improve the stage contract and rerun that stage |
| Source HTTP error or blocked download | Inspect the source note; choose an accessible source and rerun discovery |
| No extractable PDF text | Supply a text-based PDF or manually prepared Markdown; OCR is outside this release |
| Context exceeds its character limit | Reduce source selection or input scope; the application does not silently truncate the prompt |
| Source text seems incomplete | Inspect omitted segment counts and full normalized text; adjust the plan or source inventory |
| Excerpt does not match | Copy an exact excerpt from the named selected segment; check PDF extraction corrections |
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
