# ICM Research Pipeline

A local, inspectable research prototype that turns a question and optional PDF/Markdown
documents into an evidence-backed report. **LangGraph controls execution; Interpretable
Context Methodology (ICM) organizes scoped context and editable handoffs.** Hugging Face
provides the live model integration, and SerpApi provides web discovery.

**Status - 1 December 2026:** offline workflow, review/resume behavior, and replay are
verified, with 53 tests passing. Hugging Face returned a schema-valid live Scope plan,
and an independent SerpApi search returned 10 results. The workflow is paused for Scope
review; an end-to-end live report has not yet been generated. See
[live validation evidence](docs/live-validation.json). The included synthetic examples
are not fresh research or evidence of model quality.

## Assignment coverage

| Requirement | Implementation and evidence |
| --- | --- |
| Investigate LangGraph architecture | Six-stage StateGraph, explicit routing, review interrupts, and SQLite checkpoints; [architecture](docs/architecture.md) |
| Use Hugging Face | InferenceClient adapter with strict schemas and bounded retries; authenticated, schema-valid live Scope response verified |
| Use the specified search engine | SerpApi Google Search adapter; account authentication and one real search verified on 1 December |
| Use the attached ICM paper | Five-layer context hierarchy, Markdown stage contracts, scoped inputs, editable handoffs; [paper notes](docs/icm-paper-notes.md) |
| Make the project reproducible | Python 3.11, uv lockfile, content hashes, saved requests/responses, review snapshots, and strict replay |
| Support research across topics | Topic-independent live interfaces; architecture and urban-tree examples demonstrate the same workflow with synthetic data |
| Prioritize learning and documentation | Guided exercises, glossary, decision log, evaluation rubric, and [submission/rehearsal guide](docs/submission-guide.md) |

ICM satisfies the assignment's ICM/Obsidian/Graphify option. Reports also use standard
Markdown links and can be opened in Obsidian without plugins. Graphify is outside this version.

## Quick start: no keys required

Requires Python 3.11 and [uv](https://docs.astral.sh/uv/). From the repository root:

```sh
uv sync --locked --no-editable
uv run --no-editable research demo
```

The demo prints a run ID and pauses after the scope stage. Open the file it prints,
review or edit it, then advance with that same ID:

```sh
uv run --no-editable research status RUN_ID
uv run --no-editable research review RUN_ID --approve
```

Repeat for each stage. `--auto-approve` explicitly skips the manual pauses for a scripted
demonstration; it does not bypass mechanical validation:

```sh
uv run --no-editable research demo --auto-approve
uv run --no-editable research demo --topic urban-trees --auto-approve
```

The fixture adapter supplies known responses instead of contacting a model or search API.
It can demonstrate file edits and control flow but cannot research a new question.

## How the workflow works

```mermaid
flowchart LR
    A[Scope] --> B[Discover]
    B --> C[Read]
    C --> D[Evidence]
    D --> E[Draft]
    E --> F[Verify]
    F --> G[Export report]
    D -->|At most one follow-up round| B
```

A review gate follows every stage. The follow-up branch also requires available source
and search budget. Remaining gaps are reported rather than searched indefinitely.

| Stage | Responsibility | Authoritative handoff |
| --- | --- | --- |
| 01 Scope | Turn the question into subquestions and search queries | `plan.json` |
| 02 Discover | Search, deduplicate, and select candidate sources | `sources.json` |
| 03 Read | Extract text with page/paragraph identifiers; record omissions | Source catalog and marked Markdown text |
| 04 Evidence | Connect claims to short exact excerpts; identify gaps and conflicts | `evidence.json` |
| 05 Draft | Synthesize approved evidence using `[E1]` citation markers | `draft.md` |
| 06 Verify | Check IDs/excerpts in Python and assess semantic support with the model | `audit.json` |

Fetching, parsing, deduplication, validation, and export are deterministic Python work.
Live planning, interpretation, drafting, and semantic review use the model. This is a
mostly structured workflow with one bounded model-guided search loop, not a team of
autonomous agents.

## How LangGraph and ICM fit together

ICM answers **what context should this stage receive, and what files should it produce?**
LangGraph answers **which stage runs next, where should it pause, and how does it resume?**

1. `IDENTITY.md` establishes the workspace and instruction/data boundary.
2. Root `CONTEXT.md` explains task routing and conventions.
3. Each numbered stage has a `CONTEXT.md` contract declaring its inputs, process, outputs,
   and verification rules.
4. `references/` holds stable policy and conventions.
5. Each `runs/<run-id>/` directory holds that run's working artifacts.

The loader reads declared inputs instead of passing the entire workspace to every call.
At a review gate, the application reloads edited files, validates them, records their
hashes, and snapshots them. LangGraph checkpoints preserve the control state separately.
Generation and review occupy separate nodes because an interrupted node restarts on resume.

This is a **hybrid adaptation** of ICM. The paper proposes filesystem structure as an
alternative to framework orchestration for suitable sequential work. This assignment
uses its context design alongside LangGraph; folder renaming alone does not rewire the graph.

## Inspect and replay the submitted examples

- [Architecture walkthrough report](examples/architecture/report.md): the saved walkthrough
  resumed from Scope, with edits to the plan and evidence before subsequent stages.
- [Urban-tree example report](examples/urban-trees/report.md): the same interfaces with
  fictional observations, illustrating inference, conflict, and missing evidence.
- [Example provenance and replay notes](examples/README.md).

Both examples are synthetic, contain no account keys or user-uploaded documents, and
were prepared through assistant automation. Review snapshots demonstrate the mechanics;
they do not establish that the project owner has independently rehearsed the workflow.

Strict replay checks code and dependency compatibility and never calls external APIs.
The saved examples were produced with Python 3.11.8:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --python 3.11.8 --no-editable python scripts/replay_example.py architecture
uv run --python 3.11.8 --no-editable python scripts/replay_example.py urban-trees
```

Replay must produce a byte-identical report with zero external requests. Missing responses,
changed code, or incompatible dependencies stop replay rather than falling back to live calls.
To replay your own completed run, use `research replay RUN_ID`. Use `research rerun RUN_ID
--from 04` to regenerate an earlier stage and archive dependent outputs.

## Configure real research

Create a fine-grained Hugging Face token with **Make calls to Inference Providers**
permission and obtain a SerpApi key. Confirm that the accounts have inference credits
and search quota. Save them using hidden prompts in your own Terminal:

```sh
uv run --no-editable python scripts/configure_keys.py
```

The helper writes the ignored `.env` file with owner-only permissions and preserves
model settings. Then let uv load the file for the command:

```sh
uv run --env-file .env --no-editable research doctor
uv run --env-file .env --no-editable research run "When do LangGraph and ICM help a research workflow?" --mode live --max-sources 3 --max-search-calls 2 --max-model-calls 8
```

Add `--input /path/to/paper.pdf` for a local PDF or Markdown document. The doctor checks
presence only. A successful structured scope response verifies model/provider compatibility;
a successful live search verifies SerpApi for that run. Inspect its manifest for the results.
See [live setup](docs/live-setup.md) for account links, permissions, billing, and recovery.
The current profile uses SDK provider `auto` with model `Qwen/Qwen3-32B:deepinfra`:
the unified router handles the request, while the suffix pins DeepInfra. The first
live Scope response succeeded after prepaid inference credits were added.

`.env` and run data are excluded from Git. The application itself does not load `.env`;
the `uv run --env-file .env` flag does. Never add real credentials to the repository.
Default caps are 5 search attempts, 8 selected sources, 16 model attempts, and one follow-up
round. Request caps are not exact dollar budgets; provider billing remains authoritative.

## Verify the repository

```sh
uv run --no-editable pytest
uv run --no-editable ruff check .
uv run --no-editable python scripts/check_submission.py
```

The submission check runs tests and lint, executes both offline topics, and checks report
replay. It writes a local machine-readable result to `.checks/submission.json` and never
selects live mode. See the [validation record](docs/validation.md) for observed results.
The first installation requires downloads unless the pinned distributions are already cached.

## Limits and interpretation

- Topic-independent interfaces do not guarantee a complete or correct answer to every topic.
- Exact excerpt matching checks provenance within approved extracted text; it does not prove
  a claim follows from that excerpt or that its source is reliable.
- Lexical context selection can omit relevant passages. PDF tables and reading order may
  need visual checking. Full normalized text and omission notes remain available.
- Semantic review uses the same configured model as drafting and requires human judgment.
- Public text sources are supported. OCR, audio/images, authenticated pages, JavaScript
  rendering, paywall bypass, concurrency, and hosted deployment are outside this release.
- The ICM paper's informal practitioner reports do not establish a measured quality benefit
  for this Hugging Face implementation.

## Documentation and project layout

| Location | Purpose |
| --- | --- |
| `src/research_pipeline/` | CLI, graph runtime, models, adapters, extraction, and validation |
| `stages/` and `references/` | ICM contracts and stable research standards |
| `fixtures/` | Authored synthetic source material and scripted adapter inputs |
| `examples/` | Saved, shareable fixture runs and their replay records |
| `tests/` and `scripts/` | Automated checks and reproducibility helpers |
| `docs/` | Learning guide, architecture, operations, paper notes, and evaluation |
| `runs/` | Private local execution artifacts, ignored by Git |

Start with the [learning guide](docs/learning-guide.md), then use the
[submission/rehearsal guide](docs/submission-guide.md). Supporting material includes
[architecture](docs/architecture.md), [ICM paper notes](docs/icm-paper-notes.md),
[operations](docs/operations.md), [glossary](docs/glossary.md),
[decision log](docs/decision-log.md), [evaluation rubric](docs/evaluation.md),
and [learning journal](docs/learning-journal.md).

After Python source edits, rebuild with `uv sync --locked --no-editable
--reinstall-package icm-research-pipeline`. Markdown contracts are read directly from the
workspace. Commands use `--no-editable` for predictable packaged imports in this environment.

## References

- Jake Van Clief and David McDermott, [Interpretable Context Methodology, arXiv:2603.16021v2](https://arxiv.org/abs/2603.16021v2), 18 March 2026.
- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview) and [interrupt behavior](https://docs.langchain.com/oss/python/langgraph/interrupts).
- [Hugging Face structured outputs](https://huggingface.co/docs/inference-providers/en/guides/structured-output).
- [SerpApi Google Search API](https://serpapi.com/search-api).
