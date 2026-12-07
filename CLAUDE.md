# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Project layout, core commands, style, testing, and PR conventions are in AGENTS.md:

@AGENTS.md

## More commands

```sh
uv run --no-editable pytest tests/test_workflow.py::test_edit_evidence_and_source_markdown_are_consumed  # single test
uv run --no-editable pytest -k coverage                 # by keyword
node --check dashboard/static/app.js                    # optional JS syntax check; there is no frontend build

uv run --no-editable research demo --topic urban-trees  # offline; pauses at each review gate
uv run --no-editable research review RUN_ID --approve   # advance one gate
uv run --no-editable research review RUN_ID --retry     # retry a failed stage
uv run --no-editable research rerun RUN_ID --from 04    # regenerate from a stage
uv run --no-editable research replay RUN_ID             # strict offline replay
```

`--mode live` and a dashboard started with `--env-file .env` can spend Hugging Face/SerpApi credits. `demo`, `replay`, tests, and `check_submission.py` make no external calls.

**Tests and the CLI can run different code.** pytest imports from `src/` (`pythonpath` in `pyproject.toml`), while `research` and the dashboard use the installed wheel. After editing Python under `src/`, run the `--reinstall-package` sync from AGENTS.md before trying the CLI or dashboard; `check_submission.py` refuses to run when the two differ. `stages/`, `references/`, `IDENTITY.md`, and `CONTEXT.md` are read live from the workspace and need no rebuild.

## Architecture

LangGraph decides what runs next; ICM (Interpretable Context Methodology) files decide what each stage sees and produces. Research data lives in files under `runs/<run-id>/`. Graph state holds only control values, checkpointed in that run's `checkpoints.sqlite` under thread `run_id:generation`.

**Stage loop** (`engine.py`, `Runtime`): each stage in `STAGES` has a generate node and a separate `review_<stage>` node. `interrupt()` must stay first in the review node because LangGraph restarts an interrupted node on resume. `approve()` then validates the edited files, hashes the authoritative ones, snapshots them into `reviews/`, and routes. Before every stage, `check_upstream()` refuses to continue if approved files changed. Two bounded loops return to `02_discover`: source recovery after Read and one follow-up after Evidence. They share the same request budgets. In the dashboard, approving Evidence goes to Draft: `skip_follow_up()` in `dashboard/server.py` moves suggested searches into the gaps first, unless the reviewer chose **Search again first** (`follow_up`). Automatic and CLI runs still follow the graph's rule.

**Stage contracts are executable config.** `context.py` parses the Inputs table in `stages/*/CONTEXT.md`: `reference` rows go into the system prompt, `working` rows go into the untrusted-data user message, and `mechanical` rows are for Python only. A stage that needs a new artifact in its prompt needs a new `working` row, not just engine code. Bundles are frozen in `runs/<id>/factory/<generation>/` on first attempt, so contract edits affect only stages not yet attempted or a `rerun`. Over-limit context raises an error; it is never truncated.

**Models interpret; Python owns provenance.** In Evidence, the model picks passage IDs (`EvidenceSelections`) and `reporting.py` copies the exact quotes and assigns evidence IDs. Each selection also has a one-line plain-English `title` (schema 9), shown as "E3 — title": a summary that `title_issues` checks for shape, never against source text. Sources marked `reviewer_pick` at Discover are always read, and the Evidence and Draft validators require each to be quoted and cited, unless Read marked its saved text `off_topic` (it doesn't match the source's title and search preview) or the Evidence review released it in `released_picks` with a reason. A claim that a passage has nothing relevant is rejected at Evidence (`NON_ANSWER` in `reporting.py`). In Draft, it returns `ReportComposition` fields and Python renders the Markdown, references, and source trail. Prior approved evidence is carried forward unchanged during follow-up. A follow-up search registers its queries as follow-up questions F1, F2… in `SourceInventory.follow_ups`; the model tags each selection's `answers`, Python rejects unknown IDs, Draft must cite an answer for each answered question, and `provenance()` writes a **Follow-up questions** section that traces each one from sources to report sections. Exact-excerpt checks in `validation.py` are deliberately strict; don't loosen them to get a run through.

**All external access goes through `Recorder`** (`adapters.py`). Requests are content-addressed by hash in `recordings/`, scrubbed of credentials, and counted against `Limits` before the call is made. Replay has no client at all, so a cache miss is an error. Changing a prompt, schema, or request shape therefore changes cache keys. `FixtureClient` scripts responses for exactly two topics, `architecture` and `urban-trees`; those names are also hardcoded in `engine.py`, `cli.py`, and `dashboard/server.py`.

**Dashboard** (`dashboard/server.py`): a stdlib HTTP server bound to loopback, with a single background worker that drives the same `Runtime` and per-run `run_lock` as the CLI. It is kept outside `src/research_pipeline/` so UI changes don't alter the implementation hash.

## Implementation hash and legacy runtimes

`implementation_hash()` covers every top-level `src/research_pipeline/*.py` file. Each run records it, so **any edit to those files, even a comment, means runs created with the previous code can no longer be resumed, rerun, or replayed** ("No trusted runtime is bundled"), unless that version is bundled under `legacy/`.

- `legacy/v1` through `legacy/v8` are byte-for-byte snapshots pinned by the hashes in `VERSIONS` in `compat.py`; `legacy/workspace_v*` holds their contracts. Never edit, lint-fix, or reformat any of it. Changed Python fails an integrity check; changed contracts are not hash-checked and would silently alter old runs. Watch for `ruff check --fix .`, which includes this directory.
- The current schema-9 runtime is not bundled. Before editing it once real runs exist, copy the outgoing `src/research_pipeline/*.py` and contracts to `legacy/v9` and `legacy/workspace_v9`, then register the hash in `VERSIONS`.
- The dashboard and CLI read `stages/` live but use the installed Python. Edit contracts last, then rebuild and restart straight away, and start no live run in between.
- `research upgrade RUN_ID` is the other route for an old run: it makes a new guarded copy that inherits the approved Scope.
- `examples/` were recorded with the schema-4 runtime and replay through `legacy/v4`, with a byte-identical report required. `check_submission.py --publish-examples` overwrites them.

## Further reading

`docs/architecture.md` (data flow and handoff authority), `docs/operations.md` (commands and troubleshooting), `docs/source-guardrails.md` (coverage and budget policy), `docs/report-quality.md` (report structure), `docs/decision-log.md` (why things are this way).
