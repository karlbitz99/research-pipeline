# Learning guide: five runnable milestones

Work from the project root. Install with `uv sync --locked --no-editable`.
Commands use `--no-editable` because editable installs can fail to import on macOS.
After changing Python source, rebuild with
`uv sync --locked --no-editable --reinstall-package icm-research-pipeline`.
Markdown contracts and references are read directly from the workspace.

Keep a copy of the [learning journal](learning-journal.md) for your own observations.
You do not need API keys for milestones 1–3 or the fixture part of milestone 5.

## Milestone 1 — Understand the architecture

Read [the architecture](architecture.md), [the ICM notes](icm-paper-notes.md), and the
stage contracts in numerical order. Then run:

```sh
uv run --no-editable research doctor
uv run --no-editable research demo
```

Expected: the doctor reports credential presence without printing values. The demo
prints a run ID, identifies itself as scripted, and pauses at `01_scope`.
Open its `plan.json` and `plan.md`. Replace `RUN_ID` below with the printed ID:

```sh
uv run --no-editable research status RUN_ID
```

Code to inspect: `models.py` defines handoff shapes; `context.py` builds the prompt;
`engine.py` connects nodes and review gates. In `adapters.py`, the fixture client is
scripted Python, while the live client calls real APIs. This is why an offline demo
can teach plumbing without establishing model quality.

Exercise: map each file in the first stage's Inputs table to one of ICM's five layers.
Explain back: what does LangGraph control, and what does the folder hierarchy control?
Why is this project a hybrid rather than filesystem-only ICM?

## Milestone 2 — Review, edit, and resume

While paused at `01_scope`, edit the question field in `plan.json` to a clearer wording
of the same topic. Save the file, then run:

```sh
uv run --no-editable research review RUN_ID --approve
```

Expected: the workflow advances to `02_discover` without repeating scope generation.
Inspect `sources.json`, then approve it. Inspect stage 03 text and `coverage.json` before
approval. Insufficient source coverage requires an explicit decision; the exercise at the
end of this milestone walks through it. At stage 04, read `evidence.json` alongside `evidence.md`. Edit the wording of one claim while
preserving its source ID, segment ID, and excerpt. Approve to reach the draft.

Expected: the draft uses the edited claim. The review snapshot records before/after
hashes. The fixture renderer uses approved evidence, but cannot interpret arbitrary
new instructions or invent new research. To test whether prompt wording changes model
behavior, use a live run after milestone 4.

Finish the run by approving the draft and audit. Try strict replay:

```sh
uv run --no-editable research replay RUN_ID
```

Expected: a new replay run completes with the same report and zero external requests.
Compare manifests: identity and execution statistics differ, while the report matches.

Exercise: start another demo, change a draft sentence at its review gate, and inspect
its saved snapshot. Explain back: what did your Scope edit change downstream? Why are
generation and review separate nodes? What is the difference between a checkpoint, a
response cache, and an artifact revision?

Coverage exercise: start a guided architecture demo in the dashboard. At Discover, edit
`sources.json` to keep just one source and no reserves, then save and approve it. Read should
show one usable source against a target of two and stop before Evidence. Try continuing with
limited coverage without a reason; it must be rejected. Add a short synthetic Markdown document
with **Add PDF or Markdown** and inspect the new run's inherited Scope, input snapshot, and
readable text. Check that the original run's brief and source inventory were preserved.
Explain back: why can three selected pages yield only one usable source? Why does a retry use
a download attempt but a cache hit does not? What does the origin check leave uncertain? Which
files would let a reviewer reconstruct a limited-coverage decision? The full policy is in
[source guardrails](source-guardrails.md).

## Milestone 3 — Follow a document into evidence

Download the PDF of the ICM paper,
[arXiv:2603.16021v2](https://arxiv.org/abs/2603.16021v2), and pass its path. If you saved it to
your Downloads folder:

```sh
uv run --no-editable research demo --input ~/Downloads/2603.16021v2.pdf
```

Approve scope and discovery. At stage 03, locate the paper in `sources.json` and open
its corresponding text file. Find a page marker such as `p5-b1`. Compare extraction
with the original PDF. Inspect `documents.json`: lexical selection retains a subset
for the model, while the full normalized text remains on disk.

The scripted model only knows its teaching-source facts. It does not analyze this new
PDF automatically. To practice the handoff, at stage 04 add a short evidence item from
one selected PDF segment: use a new sequential evidence ID, the paper's source ID, the
segment ID, and an exact excerpt of at most 600 characters. Label your interpretation
and explain its limits. Approve and observe the draft include your contribution.

Expected: a mismatched excerpt blocks approval; a matching excerpt passes the mechanical
check. Passing that check does not prove that your interpretation follows from the passage.

Exercise: correct an extraction error before approving stage 03, preserving its markers.
Explain back: which text does the next stage consume? Why can PDF tables require visual
review? Why are a search snippet and a quoted source passage different kinds of input?

## Milestone 4 — Connect live services

Read [live setup](live-setup.md) and save your keys with `scripts/configure_keys.py`, then:

```sh
uv run --env-file .env --no-editable research run "When do LangGraph and ICM help a research workflow?" --mode live
```

Expected: the first structured scope response checks the configured Hugging Face
model/provider/schema combination. Search begins only after you approve the plan.
Missing credentials stop before run creation; unavailable models, exhausted credits,
or unsupported schemas stop with an actionable message. No fallback model is chosen.

Complete the reviews. Inspect the manifest's integration status and usage rather than
assuming a passing fixture means the live services work. The default caps limit requests,
not exact dollar charges. Do not fund an account solely to complete the offline exercises.

Exercise: change a stage contract, rerun that stage, and compare the frozen prompts
and resulting output. Explain back: why can identical live requests still produce
different prose? What should remain deterministic during replay?

## Milestone 5 — Evaluate and explain

```sh
uv run --no-editable research demo --topic urban-trees --auto-approve
uv run --no-editable pytest
uv run --no-editable ruff check .
```

Expected: a second domain uses the same pipeline; the report prominently identifies
its fictional observations. Tests verify behavior and boundaries, not scientific
claims or live model quality.

Score a report using [the evaluation rubric](evaluation.md), then follow
[the walkthrough](walkthrough.md). For the urban-tree question, a live
run is needed to retrieve real scientific evidence; the fixture is not an answer.

Exercise: identify one valid citation whose claim still needs semantic review. Write
down a failure, trace it to a stage, and decide whether to edit this run's artifact or
improve the stable contract for future runs. Explain back: what evidence would justify
calling this system useful, reliable, or better than a simpler workflow?
