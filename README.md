# Research Relay

**Pass the evidence.** Research Relay turns a question into a cited report in six stages.
It pauses after each one so you can check, edit, and approve the work before it moves on.

It runs on your own computer, through a dashboard or the command line. Every finding in a
report links back to an exact quote and the saved source it came from.

- **LangGraph** decides which stage runs next, where to pause, and how to resume.
- **Interpretable Context Methodology (ICM)** decides what each stage reads and which files
  it hands on.
- **Hugging Face** provides the language model, and **SerpApi** provides web search.

This is a learning project and a working prototype, not a finished research product. Read
[What to trust](#what-to-trust) before relying on a report.

**Contents:** [Quick start](#quick-start-no-keys-needed) · [Dashboard](#the-dashboard) ·
[How it works](#how-it-works) · [Live research](#live-research) ·
[What to trust](#what-to-trust) · [Replay](#replay-and-rerun) ·
[Project status](#project-status) · [Assignment](#assignment-coverage) ·
[Development](#development) · [Documentation](#documentation)

## Quick start: no keys needed

You need Python 3.11 and [uv](https://docs.astral.sh/uv/). From the project folder:

```sh
uv sync --locked --no-editable
uv run --no-editable python dashboard/server.py
```

Open **http://127.0.0.1:8765** and choose **Try demo**. The demos use the real workflow with
scripted answers and made-up sources. They need no accounts and make no outside calls, but
they can't research a new question. The first install downloads packages.

To use the command line instead:

```sh
uv run --no-editable research demo
uv run --no-editable research status RUN_ID
uv run --no-editable research review RUN_ID --approve
```

The demo prints its run ID, the file to review, and the next command. Repeat the `review`
command for each stage. Add `--topic urban-trees` for the second demo, or `--auto-approve`
to skip the pauses.

## The dashboard

A gold baton on a running track shows which stage has the work. At each pause you can:

1. **Read** the stage's output: the plan, sources, extracted text, evidence, draft, or audit.
2. **Edit** it with **Edit handoff**, then **Validate & save**. Invalid edits are rejected.
3. **Approve** it with **Approve & pass baton**. The next stage uses your edited files.

The baton can go back. If sources are too thin or the evidence has gaps, the run can return
to Discover for another lap, and the track says so.

Uncheck **Pause for my review at each stage** to run automatically. It still stops if there
are too few usable sources. Saved runs stay in the sidebar, and you can close the dashboard
at a review and continue later.

The dashboard is for one person on one computer. API keys stay on the local server. See the
[dashboard guide](docs/dashboard.md) for a full walkthrough and troubleshooting.

## How it works

```mermaid
flowchart LR
    A[Scope] --> B[Discover]
    B --> C[Read]
    C -->|Enough sources, or limits accepted| D[Evidence]
    C -->|Too few sources: one retry| B
    D --> E[Draft]
    E --> F[Verify]
    F --> G[Report]
    D -->|Gaps found: one follow-up| B
```

| Stage | What happens | Who does it | Main file to review |
| --- | --- | --- | --- |
| 1. Scope | Splits the question into subquestions and searches | Model | `plan.json` |
| 2. Discover | Searches, removes duplicates, ranks and selects sources | Python and SerpApi | `sources.json` |
| 3. Read | Downloads sources, extracts text, checks coverage | Python | `sources.json`, `coverage.json`, `texts/` |
| 4. Evidence | Chooses passages and says what each one shows | Model chooses, Python copies the quotes | `evidence.json` |
| 5. Draft | Writes the argument from approved evidence | Model writes, Python adds layout and references | `draft.md` |
| 6. Verify | Checks citations and quotes, then reviews support | Python checks, model reviews | `audit.json` |

Both return loops share the run's request limits. Gaps that remain are listed in the report.

### LangGraph and ICM together

| | LangGraph | ICM |
| --- | --- | --- |
| Question it answers | What runs next? | What should this stage see and produce? |
| Where it lives | `src/research_pipeline/engine.py` | `IDENTITY.md`, `CONTEXT.md`, `stages/`, `references/` |
| What it saves | Checkpoints, so a run can resume | Readable files, so a person can review |

Each stage has a contract, `stages/<stage>/CONTEXT.md`. Its Inputs table is live
configuration: the program reads it to decide what goes into that stage's prompt. At each
approval, the program validates the files, records their hashes, and saves a snapshot.

This is a **hybrid**. The ICM paper proposes folders and files as an alternative to an
orchestration framework for suitable step-by-step work. This project uses ICM's context
design alongside LangGraph. See [architecture](docs/architecture.md) and the
[paper notes](docs/icm-paper-notes.md).

## Live research

Live runs use your own accounts and **can cost money**.

1. Create a fine-grained Hugging Face token that can make calls to Inference Providers, and
   get a SerpApi key. Check that both accounts have credit or quota.
2. Save the keys with hidden prompts. They go into `.env`, which Git ignores:

   ```sh
   uv run --no-editable python scripts/configure_keys.py
   ```

3. Check that the keys load. This sends no requests:

   ```sh
   uv run --env-file .env --no-editable research doctor
   ```

4. Start the dashboard with your keys:

   ```sh
   uv run --env-file .env --no-editable python dashboard/server.py
   ```

Or start a live run from the command line. Add `--input /path/to/paper.pdf` to include a
local PDF or Markdown file:

```sh
uv run --env-file .env --no-editable research run "Your question" --mode live
```

Default limits for a new run:

| Limit | Default |
| --- | --- |
| Model requests | 8 in the dashboard, 16 on the command line |
| Search requests | 5 |
| Download attempts | 8 |
| Usable sources to aim for | 3 |
| Sources processed at most | 8 |
| Candidate sources kept | 10 |
| Output tokens per model reply | 4,000 |

Retries count toward these limits; saved responses do not. They cap requests, not spending,
so your provider's bill is the final word. The default model is `Qwen/Qwen3-32B:deepinfra`.
Set `HF_MODEL_ID` and `HF_PROVIDER` in `.env` to change it. See
[live setup](docs/live-setup.md) for permissions, billing, and recovery.

## What to trust

**A verified citation means the quote is real, not that the claim is true.** Python checks
that each quote appears exactly in the approved source text. It can't tell whether the quote
supports the claim, or whether the source is reliable. That is your job at each review.

Known weaknesses in the current version:

- **Claims can drift from their quotes.** This has happened in live runs, and quotes can be
  cut off mid-sentence. Compare each claim with its quote at the Evidence review.
- **A follow-up can ignore its new sources** and wrongly list finished searches as not done.
- **Drafts can overstate findings** or leave out approved evidence.
- **Important text can be missed.** Passages are ranked by matching words, so one that makes
  the point in different words can be left out. Read shows what was left out and lets you
  add it.
- **Two-column pages can be scrambled.** Check tables and reading order against the original.
- **Source ranking is imperfect.** Popular articles can rank above research papers, and
  references can lack authors and dates.
- **Verify is not independent.** Its review uses the same model that wrote the draft.

Not supported: scanned documents (OCR), audio, images, pages that need a login or
JavaScript, paywalled text, several users at once, and web hosting.

Most of these come from one closely reviewed live run and are listed, with likely fixes, in
the [core fixes plan](docs/core-fixes-plan.md). Use the [evaluation rubric](docs/evaluation.md)
to score a report yourself.

## Replay and rerun

Each run keeps its requests, responses, and your approved edits in `runs/<run-id>/`.

```sh
uv run --no-editable research replay RUN_ID
uv run --no-editable research rerun RUN_ID --from 04
uv run --no-editable research upgrade RUN_ID
```

- **Replay** rebuilds a finished run from saved responses only. It never calls outside
  services, and it stops if a response is missing or the code or packages don't match.
- **Rerun** regenerates one stage and everything after it, and archives the earlier output.
  It can make paid calls on a live run, so load your keys with `--env-file .env`.
- **Upgrade** copies an older run into the current version and keeps its approved Scope.

Two finished examples are included: [architecture](examples/architecture/report.md) and
[urban trees](examples/urban-trees/report.md). Both use made-up sources and were prepared
with assistant automation. They show how the workflow behaves, not real findings. To check
that they rebuild byte for byte:

```sh
uv run --no-editable python scripts/replay_example.py architecture
uv run --no-editable python scripts/replay_example.py urban-trees
```

They were recorded with Python 3.11.8. See the [example notes](examples/README.md).

## Project status

As of 2 December 2026:

- **Tests:** 172 Python tests and 25 dashboard progress tests pass. They use no keys and make
  no paid calls.
- **Live runs:** five have finished, two of them on the current version (schema 4).
- **Quality:** not yet measured. In one schema 4 run, 8 of 9 approvals needed edits. In the
  other, all 9 were approved without edits, and its report has not been independently checked.
- **Next:** the fixes in the [core fixes plan](docs/core-fixes-plan.md). Steps 0 to 3 are built.
  Step 4, checking each draft sentence against its evidence, is not started.

## Assignment coverage

This summary comes from the project's own notes. A line-by-line trace to the original
assignment is still to be written.

| Requirement | How it is met | Where to look |
| --- | --- | --- |
| Investigate LangGraph | Six-stage graph with explicit routing, review pauses, and SQLite checkpoints | [Architecture](docs/architecture.md) |
| Use Hugging Face | Model client with strict schemas and limited retries, used in live runs | [Live setup](docs/live-setup.md) |
| Use the specified search engine | SerpApi Google Search, used in live runs | [Source guardrails](docs/source-guardrails.md) |
| Use the attached ICM paper | Layered context, stage contracts, and editable handoffs | [Paper notes](docs/icm-paper-notes.md) |
| Make it reproducible | Locked packages, hashes, saved responses, and strict replay | [Replay](#replay-and-rerun) |
| Support different topics | The same workflow for any text question, with two demo topics | [Examples](examples/README.md) |
| Prioritize learning and documentation | Guided exercises, glossary, decision log, and rubric | [Documentation](#documentation) |

ICM covers the assignment's ICM/Obsidian/Graphify choice. Reports are plain Markdown and
also open in Obsidian. Graphify is not used.

## Development

```sh
uv run --no-editable pytest
uv run --no-editable ruff check .
node --test tests/test_relay.cjs
uv run --no-editable python scripts/check_submission.py
```

Node is optional. `check_submission.py` runs the tests and lint, completes both demos, and
checks replay without live calls. It adds demo and replay runs to your `runs/` folder.

- **After editing Python in `src/`, rebuild** before using the CLI or dashboard:

  ```sh
  uv sync --locked --no-editable --reinstall-package icm-research-pipeline
  ```

- **Editing the Python files directly in `src/research_pipeline/` locks out existing runs.**
  They can't resume, rerun, or replay unless the outgoing version is first saved under
  `legacy/`. Versions 1 to 3 are saved there; the current one is not yet. Read
  [CLAUDE.md](CLAUDE.md) first.
- **Dashboard changes don't affect saved runs**, because `dashboard/` is separate.
- **Never commit** `.env`, API keys, or anything in `runs/`. Git ignores `.env` and `runs/`. That also means
  Git does not back up your research, so keep a separate copy of `runs/`.

| Folder | Contents |
| --- | --- |
| `src/research_pipeline/` | Workflow, command line, model and search clients, and checks |
| `dashboard/` | Local server and web page |
| `stages/`, `references/` | ICM stage contracts and shared research rules |
| `fixtures/`, `examples/` | Made-up demo sources and two saved example runs |
| `tests/`, `scripts/` | Automated checks and helper scripts |
| `docs/` | Guides, design notes, and validation records |
| `runs/` | Your private runs, ignored by Git |

The display name is Research Relay. The command is still `research` and the package is still
`icm-research-pipeline`, so existing runs keep working.

## Documentation

| If you want to | Read |
| --- | --- |
| Learn the project step by step | [Learning guide](docs/learning-guide.md), [glossary](docs/glossary.md), [learning journal](docs/learning-journal.md) |
| Present it to a mentor | [Mentor walkthrough](docs/mentor-walkthrough.md), [submission guide](docs/submission-guide.md) |
| Use it day to day | [Dashboard guide](docs/dashboard.md), [operations](docs/operations.md), [live setup](docs/live-setup.md) |
| Understand the design | [Architecture](docs/architecture.md), [decision log](docs/decision-log.md), [ICM paper notes](docs/icm-paper-notes.md) |
| Judge a report | [Evaluation rubric](docs/evaluation.md), [report quality](docs/report-quality.md), [source guardrails](docs/source-guardrails.md) |
| See what was tested and what went wrong | [Validation record](docs/validation.md), [Evidence failure](docs/evidence-debug.md), [quotation review](docs/evidence-review.md), [follow-up evidence](docs/followup-evidence.md) |
| See what comes next | [Core fixes plan](docs/core-fixes-plan.md) |

## References

- Jake Van Clief and David McDermott,
  [Interpretable Context Methodology, arXiv:2603.16021v2](https://arxiv.org/abs/2603.16021v2), 18 March 2026.
- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview) and
  [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts).
- [Hugging Face structured outputs](https://huggingface.co/docs/inference-providers/en/guides/structured-output).
- [SerpApi Google Search API](https://serpapi.com/search-api).
