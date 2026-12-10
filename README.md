# Research Relay

**Pass the evidence.** Research Relay turns a question into a cited report in six stages.
By default, it pauses after each one so you can check, edit, and approve the work before it
moves on. It runs on your own computer, through a dashboard or the command line, and every
report paragraph cites evidence that links to the saved source text.

![A Read review in the dashboard: the relay track, the stage panel, and the scoreboard](docs/images/dashboard-review.png)

- **LangGraph** decides which stage runs next, where to pause, and how to resume.
- **Interpretable Context Methodology (ICM)** decides what each stage reads and which files
  it hands on.
- **Hugging Face** provides the language model, and **SerpApi** provides web search.

This is a learning project and a working prototype, not a finished research product. Read
[What to trust](#what-to-trust) before relying on a report.

## Quick start: no keys needed

From the project folder, on macOS or Linux:

```sh
./scripts/start.sh
```

The script installs [uv](https://docs.astral.sh/uv/) if it's missing (it asks first), then
**Python 3.11.8** to match the saved examples and the locked dependencies. It runs an offline
demo to check the install, offers to save keys for live research, and opens the dashboard at
**http://127.0.0.1:8765**. Run it again whenever you want the dashboard; it skips the steps
that are already done. `./scripts/start.sh --help` lists the options, such as `--offline` to
start without loading your keys.

To set up by hand instead, install uv and run:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python dashboard/server.py
```

In the dashboard, choose **Try demo**. The demos use the real workflow with
scripted answers and made-up sources. They need no accounts and make no outside calls, but
they can't research a new question.

To use the command line instead:

```sh
uv run --no-editable research demo
uv run --no-editable research review RUN_ID --approve
```

The demo prints its run ID, the file to review, and the next command. Repeat `review` for each
stage. Add `--topic urban-trees` for the second demo, or `--auto-approve` to skip the pauses.

## The dashboard

A gold baton on a relay track shows which stage has the work. At each pause you **read** the
stage's output, **edit** the handoff if needed (**Edit handoff**, then **Validate & save**), and
**approve** it with **Approve & pass baton**. The next stage works from the file you approved.
Edits are checked for format and exact quotes before they are saved.

Uncheck **Pause for my review at each stage** to run automatically; a run still stops if Read
finds too few sources. Saved runs stay in the sidebar, so you can close the dashboard and
continue later. Each step shows the model calls, tokens, cost, searches, and downloads it used,
and a finished report can be saved as a PDF. The [dashboard guide](docs/dashboard.md) walks
through every stage.

![A finished report with the citation inspector open](docs/images/dashboard-report.png)

**On an iPhone**, you can open the dashboard on your Mac from the phone over Tailscale
([phone remote](docs/phone-remote.md)), or build an app that runs the whole pipeline on the
phone ([iPhone app](docs/ios.md)).

## How it works

```mermaid
flowchart LR
    A[Scope] --> B[Discover]
    B --> C[Read]
    C -->|Enough sources, or limited coverage accepted| D[Evidence]
    C -->|One reviewed source-recovery round| B
    D --> E[Draft]
    E --> F[Verify]
    F --> G[Report]
    D -->|Search again first: one follow-up| B
```

| Stage | What happens | Who does it | Main file to review |
| --- | --- | --- | --- |
| 1. Scope | Splits the question into subquestions and searches | Model | `plan.json` |
| 2. Discover | Searches, removes duplicates, ranks and selects sources | Python and SerpApi | `sources.json` |
| 3. Read | Downloads sources, extracts text, checks coverage | Python | `sources.json`, `coverage.json`, `texts/` |
| 4. Evidence | Chooses passages and says what each one shows | Model chooses, Python copies the quotes | `evidence.json` |
| 5. Draft | Writes the argument from approved evidence | Model writes, Python adds layout and references | `draft.md` |
| 6. Verify | Checks citations and quotes, then reviews support | Python checks, model reviews | `audit.json` |

The two loops back to Discover run at most once each and share the run's request limits. Gaps
that remain are listed in the report.

LangGraph answers "what runs next?" and saves checkpoints so a run can resume. ICM answers "what
should this stage see and produce?" and keeps every handoff as a readable file. Each stage has
a contract, `stages/<stage>/CONTEXT.md`, whose Inputs table decides what goes into that stage's
prompt. The ICM paper proposes folders and files as an alternative to an orchestration
framework; this project uses ICM's context design alongside LangGraph instead. See
[architecture](docs/architecture.md) and the [paper notes](docs/icm-paper-notes.md).

## Live research

Live runs use your own accounts and **can cost money**.

1. Create a fine-grained Hugging Face token that can make calls to Inference Providers, and
   get a SerpApi key. Check that both accounts have credit or quota.
2. Save the keys with hidden prompts. They go into `.env`, which Git ignores.
   `./scripts/start.sh` offers this step when `.env` has no keys, or run it yourself:

   ```sh
   uv run --no-editable python scripts/configure_keys.py
   ```

3. Start the dashboard with your keys and choose **New research**. `./scripts/start.sh`
   loads `.env` when it holds both keys; by hand:

   ```sh
   uv run --env-file .env --no-editable python dashboard/server.py
   ```

Or run from the command line; `--input` adds a local PDF or Markdown file:

```sh
uv run --env-file .env --no-editable research run "Your question" --mode live --input paper.pdf
```

Always pass `--env-file .env`: the command line doesn't read `.env` by itself, and without the
saved profile it uses a different model provider. A new run is capped at 5 searches, 8 downloads, and 8 model requests
in the dashboard (16 on the command line). The caps limit requests, not spending, so your
provider's bill is the final word. [Live setup](docs/live-setup.md) covers permissions, the
model profile, every limit, and recovery.

## What to trust

**Citation checks confirm that a quote appears in the saved source text, not that the claim
is true.** Python checks evidence IDs and exact quotes. Citations attach to paragraphs, not to
each sentence. The model's own review is advice only, and it is the same model that wrote the
draft. Check whether the original source supports the claim, and whether it is reliable,
yourself.

Known weaknesses in the current version:

- **Claims can drift from their quotes**, and quotes can be cut off mid-sentence. Compare each
  claim with its quote at the Evidence review.
- **A follow-up can ignore its new sources** and wrongly list finished searches as not done.
- **Drafts can overstate findings** or leave out approved evidence.
- **Important text can be missed.** Passages are ranked by matching words, so one that makes
  the point in different words can be left out. Read shows what was left out and lets you
  add it.
- **Two-column pages can be scrambled.** Check tables and reading order against the original.
- **Source ranking is imperfect.** Popular articles can rank above research papers, and
  references can lack authors and dates.

Not supported: scanned documents (OCR), audio, images, pages that need a login or JavaScript,
paywalled text, several users at once, and web hosting. The [roadmap](docs/roadmap.md) lists
the planned fixes, and the [evaluation rubric](docs/evaluation.md) helps you score a report.

## Replay and saved examples

Each run keeps its requests, responses, and your approved edits in `runs/<run-id>/`. Replay
rebuilds a finished run from those alone. It never calls outside services, and it stops if a
response is missing or the code or packages don't match:

```sh
uv run --no-editable research replay RUN_ID
```

Two finished examples are included: [architecture](examples/architecture/report.md) and
[urban trees](examples/urban-trees/report.md). Both use made-up sources, and their review edits
were scripted, so they show the workflow, not real findings. To check that they rebuild byte
for byte:

```sh
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
```

Rerunning a stage and upgrading an old run are covered in [operations](docs/operations.md).

## Project status

As of 10 December 2026:

- **Tests:** 331 pytest checks and 30 Node dashboard checks pass, without credentials or live
  calls. Both saved examples replay byte for byte.
- **Live runs:** 10 have finished end to end, on schemas 2 to 6. The current runtime (schema 9)
  has not had a live run yet; what it added is tested against mocked services.
- **Quality:** not yet measured. In one closely reviewed live run, 8 of 9 approvals needed edits.
- **Next:** checking each draft sentence against its quotes, and the fixes from that reviewed
  run. See the [roadmap](docs/roadmap.md) and the [validation record](docs/validation.md).

## Documentation

| If you want to | Read |
| --- | --- |
| Use it | [Dashboard guide](docs/dashboard.md), [operations](docs/operations.md), [live setup](docs/live-setup.md) |
| Show it to someone | [Demo guide](docs/demo-guide.md), [walkthrough](docs/walkthrough.md) |
| Learn how it works | [Learning guide](docs/learning-guide.md), [architecture](docs/architecture.md), [glossary](docs/glossary.md) |
| Judge a report | [Evaluation rubric](docs/evaluation.md), [report quality](docs/report-quality.md) |

Everything else, including the design notes, decision log, and dated history, is listed in
the [documentation index](docs/README.md).

## Development

```sh
uv run --no-editable pytest
uv run --no-editable ruff check .
uv run --no-editable python scripts/check_submission.py   # full offline check: tests, lint, demos, replay
```

- **After editing Python in `src/`, rebuild** before using the CLI or dashboard:
  `uv sync --locked --no-editable --reinstall-package icm-research-pipeline`.
- **Editing `src/research_pipeline/*.py` locks out existing runs** unless the outgoing version
  is first saved under `legacy/`. Versions 1 to 8 are saved there; the current one (schema 9)
  is not yet. Dashboard files are outside this rule.
- **Never commit** `.env`, API keys, or anything in `runs/`. Git ignores both, so keep your own
  backup of `runs/`.

[AGENTS.md](AGENTS.md) has the project layout and conventions, and [CLAUDE.md](CLAUDE.md) the
architecture rules for changing the runtime.

## References

- Jake Van Clief and David McDermott,
  [Interpretable Context Methodology, arXiv:2603.16021v2](https://arxiv.org/abs/2603.16021v2), 18 March 2026.
- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview) and
  [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts).
- [Hugging Face structured outputs](https://huggingface.co/docs/inference-providers/en/guides/structured-output).
- [SerpApi Google Search API](https://serpapi.com/search-api).

## License

Research Relay is released under the [MIT License](LICENSE).
