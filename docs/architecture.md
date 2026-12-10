# Architecture and data flow

The project separates two concerns. **ICM describes which context a stage receives
and which files it hands off. LangGraph decides when that stage runs.** A shared
model client takes a different role at each model-driven stage. There is no team of
independent agents exchanging messages.

```mermaid
flowchart TD
    A[Question and explicit local documents] --> B[01 Scope: model]
    B --> C[Human review]
    C --> D[02 Discover: SerpApi and deterministic selection]
    D --> E[Human review]
    E --> F[03 Read: public fetch and text extraction]
    F --> G[Human review]
    G -->|Coverage decision accepted| H[04 Evidence: model]
    G -->|Find more: at most one acquisition recovery| D
    H --> I[Human review]
    I -->|Gaps and available budget: at most once| D
    I --> J[05 Draft: model]
    J --> K[Human review]
    K --> L[06 Verify: Python checks and model assessment]
    L --> M[Human review]
    M --> N[Report, sources, evidence, audit, manifest]
```

## ICM's five layers in this workspace

| Layer | Location | Purpose |
| --- | --- | --- |
| 0: identity | `IDENTITY.md` | Establish the workspace and source-data boundary |
| 1: routing | `CONTEXT.md` | Describe stage roles and shared conventions |
| 2: stage contract | `stages/NN_name/CONTEXT.md` | Declare Inputs, Process, Outputs, Verify |
| 3: references | `references/` | Supply stable evidence and writing standards |
| 4: working artifacts | A single run directory | Supply the brief, source records, text, evidence, draft |

The paper uses `CLAUDE.md` as its identity file. `IDENTITY.md` is this project's
model-neutral equivalent. The application reads the layers explicitly; Hugging Face
models do not discover these files by themselves. The Inputs table is executable
configuration: `reference` enters the instruction bundle, `working` enters the data
message, and `mechanical` is used by Python without entering that model prompt.
The dashboard shows each stage's layers and Inputs table under **Artifacts > ICM
architecture and inputs**, read from that stage's frozen bundle.

Instruction bundles freeze on the first attempt at a stage, per execution generation
and follow-up round. Edit a contract before its stage starts, or use `rerun` to apply
a changed contract to an already attempted stage. Frozen bundles preserve what the
model actually saw. Prompt recordings capture the complete request and parameters.

## Graph state, files, and checkpoints

Graph state contains small control values: entry stage, review stage, total pass index,
separate acquisition/semantic round counters, and routing decisions. Files contain the
research. SQLite stores graph checkpoints under an execution thread ID derived from the run
and generation.

A stage node generates files. Its separate review node calls `interrupt()` first.
When approval arrives, that node reloads, validates, and snapshots the files. This
avoids placing completed generation before an interrupt that restarts on resume.
The official [interrupt documentation](https://docs.langchain.com/oss/python/langgraph/interrupts)
explains this behavior. The
[SQLite checkpointer](https://docs.langchain.com/oss/python/langgraph/checkpointers)
provides local persistence, not a substitute for the human-readable artifacts.

## Handoff authority

| Stage | Edit these files before approval | Generated views |
| --- | --- | --- |
| 01 | `plan.json` | `plan.md` |
| 02 | `sources.json` | Original tool responses in recordings |
| 03 | `sources.json` (including `pinned_segments`), `coverage.json`, `texts/*.md` | Selected `documents.json` |
| 04 | `evidence.json` | `evidence.md`, `passages.json` for the model, `passage_index.json` for Python, prior approved records |
| 05 | Narrative in `draft.md` | `composition.json`, generated references/trail; final linked report |
| 06 | Semantic commentary in `audit.json` | Mechanical checks recomputed on approval |

Stage 03 regenerates its selected document view after review, so text corrections
reach evidence extraction. Keep segment markers intact. Edits to source text are
recorded; original downloaded bytes remain available for comparison. Such corrections
are human contributions, not proof that the original source contained the corrected text.

Changing an earlier approved handoff requires rerunning from that stage. A rerun
archives dependent directories and final exports, starts a new checkpoint generation,
and keeps request recordings for safe reuse. Existing upstream approvals remain valid
only if their hashes still match. The original brief is snapshotted; start a new run
to change it, or edit the scoped plan at its review gate.

## Source processing and model boundaries

SerpApi returns candidate URLs. Discover pools permitted queries, canonicalizes URLs,
and keeps query provenance. Explicit local documents take priority. Web ranking combines
lexical relevance, a small education/government domain heuristic, stable search-order ties,
and host diversity. These are review aids, not proof of quality. Selected sources and
reserve candidates share a bounded pool. A likely copy of the same work on another site
stays in reserve, right behind its original, and is downloaded only if the original fails.

A follow-up round ranks differently, because the original question is already covered. Each
new find is scored against the query that found it, and the queries take turns. Old reserves
follow in the order the reviewer left them. Sites that already refused access go last. Read
then aims for one more usable source per follow-up query (at most two), within the same caps.
Discover also registers each follow-up query as a follow-up question, F1, F2…, in
`sources.json`. The list carries forward unchanged, and a source is "found for" a question
when that query is in its discovery queries. Evidence receives the list as
`follow_ups.json`, and each passage group says which questions found its source.

Read tries every selected source before any reserve, and uses reserves only to replace
inaccessible, unsupported, or duplicate text until coverage is met, within the
processed-source and download-attempt caps. Only sources with at least `min_source_prose`
characters in full sentences (default 1,200) count toward coverage, which screens out cookie
banners and catalogue pages. Thin text stays available to Evidence. Documents the user supplied
and demo fixtures count at any length. This checks form, not relevance or truth. A web
page whose saved text holds fewer than a third of the distinctive words in its own title and
search preview is `off_topic` (schema 8): usually a site's home page or a page that links to the
real document. It stays available to Evidence but does not count. Normalized text hashes remove
exact duplicates; distinct host/local origins are a baseline for diversity, not proof of
editorial independence. Partial context
selection remains usable with segment counts and omissions recorded.

A source the reviewer marks `reviewer_pick` at Discover must reach the report. Evidence's
validator requires at least one passage from each pick that has usable text, and allows one
passage more than the usual six for each. Draft's validator requires a citation from each pick
with approved evidence. A pick binds only while its saved text bears on its title: an
`off_topic` pick need not be quoted, and the model may list a pick with nothing relevant in
`unusable_picks` instead of quoting it. Python records that in `evidence.json` as a
`released_picks` entry with its reason, which the reviewer accepts by approving; approval
otherwise requires a quote from each binding pick, and rejects a claim that a passage has
nothing relevant. Python checks both and asks the model once more before the stage
fails. Verify lists any pick that an edited report no longer cites. A required passage is not
proof of strong evidence; the reviewer still judges it at Evidence review.

`coverage.json` is recomputed at Read review from the catalog and actual normalized text.
Its signature prevents a stale limited-coverage acknowledgment from approving changed data.
Insufficient coverage pauses automatic execution before Evidence. A reviewer can request
one acquisition recovery round, add a snapshotted document in a derived run, or accept
limited coverage with a reason. No usable text always blocks Evidence. The one separate
semantic follow-up after Evidence remains bounded by the same cumulative budgets.

The source policy classifies access denial, temporary network/server errors, unsupported
extraction, and exact duplicate content separately. Only transient failures receive one
retry, with a bounded Retry-After wait. Failed 403 responses are cached and are not retried
automatically. Failure/replacement history and explicit coverage decisions reach the audit
and report. See [source guardrails](source-guardrails.md) for limits and commands.

The fetcher accepts public HTTP(S) locations, validates every redirect and resolved
address, connects to that validated address, validates TLS, and limits download size.
It sends no credentials or cookies to source sites and uses no browser or JavaScript.
HTML main text is extracted by Trafilatura; PDFs use pypdf. PDF extraction preserves
page identifiers but can lose visual reading order or table structure.

Text is split into marked chunks. BM25, a standard ranking that favours rare question words,
orders the chunks of all sources together. They share one budget: the room left in the
Evidence prompt after its other parts. Each source first gets its best chunk. Half the room is
then split evenly, up to `source_chars` per source, and the rest goes to the best remaining
chunks of any source. Chunks quoted by earlier approved Evidence always stay, and a reviewer
can add others through `pinned_segments`. This is an inspectable baseline, not semantic
retrieval; it misses passages that make the point in different words. Full normalized text and
omission counts remain visible. There is no vector database. The combined context has a
separate character limit; an overflow stops with an error rather than silently dropping
declared inputs.

Models receive source material inside a JSON data envelope. They have no shell,
arbitrary file reader, or unrestricted tool execution interface. This limits what a
source instruction can cause, but does not prove the model will resist every attempt
to influence its prose. Human review and output validation still matter.

## Provenance and reproducibility

Each evidence record names a source, segment, and exact excerpt. A mechanical check
proves the excerpt occurs in the approved extracted segment. It does **not** prove
the interpretation is warranted, the source is reliable, or the research is complete.

Recordings are addressed by the hash of the full request. They include model settings,
schemas, messages, redacted provider responses, and response integrity hashes. Raw source
bytes, content hashes, dependency versions, frozen instructions, and review snapshots
make the run inspectable. File writes are atomic; a per-run lock prevents concurrent
terminal commands from mutating the same run. A killed process can leave a failed
attempt whose API charge is unknown, so exactly-once billing is not promised.

Replay creates a new run, uses frozen instructions and saved responses, and reapplies
saved review edits. Missing responses or damaged snapshots stop replay. Execution
transcripts reproduce the original budget decisions, including exhausted quotas.
Actual request counters stay zero during replay; `replay_budget` records the original
logical budget. Reports can match byte-for-byte while run IDs, manifests, review times,
and cache statistics differ. Reproducibility assumes the pinned code/dependencies and
unaltered saved artifacts; it is not a promise about new live model generations.

## Versioned runs and guarded copies

New runs use schema version 9 and `report_format: structured-v1`. Known version-1 through
version-8 runs select bundled, hash-verified runtimes under `src/research_pipeline/legacy/`;
missing frozen contracts use the corresponding trusted workspace snapshot. This preserves
old checkpoints and byte-identical replay without applying new graph or report contracts
to their saved responses. Unknown implementation hashes stop
with a version error; manifests cannot select arbitrary Python modules.

A guarded copy is an explicit new run. It validates and inherits the unchanged approved
Scope, copies explicit inputs and integrity-checked recordings, and starts at Discover.
Imported responses have zero new-run request cost, with original request counts retained
as provenance. Its `derived_from` and inherited review identify the source run. A document
upload creates the same kind of copy, keeping the original brief and history intact.

## Automatic report and provenance contract

Evidence interpretation uses `EvidenceSelections`: the model selects stable passage IDs,
while Python copies exact, contiguous source text and assigns evidence IDs. Passages are
bounded to 600 characters. The model sees them grouped by source, with the title and host, as
ID and text only; `passage_index.json` keeps the offsets into each segment. A follow-up
loads the integrity-checked prior approval, revalidates it against current text, preserves
its records and IDs, and appends additional interpretations. Each new selection lists in
`answers` the follow-up questions it helps answer; Python rejects unknown IDs, and the
reviewer can correct them. Explicit reruns create a new generation and may regenerate Evidence.

From schema 9 each selection also has a `title`: one line of plain English, about 12 words,
saying what the passage shows. Python stores it on the record next to the ID and quote it
assigned, and shows it as "E3 — title". The title is the model's summary, not a quotation, so
no exact-excerpt check applies to it. Python checks it at selection and again at approval: it
must be non-empty, one line of at most 16 words and 120 characters, not only an identifier, not
the quote copied whole, and not a non-answer (the same `NON_ANSWER` rule as the claim). A
reviewer can correct it in `evidence.json`; the approved wording reaches `evidence.md`, the
report, and `traceability.json`, and a follow-up carries it forward unchanged. Records from
earlier runs have no title, and every view shows their ID alone.

Draft inference returns `ReportComposition`, with separate main-claim, supporting-paragraph,
conclusion, disagreement, and limitation fields. Every factual paragraph field names approved
evidence IDs. Python owns Markdown layout, references, exact quotation trails, original URLs,
retrieval times, and PDF-page/normalized-segment labels. Unknown passage/evidence IDs receive
one feedback retry within the existing request budget. There are no extra normal model calls.
The Draft must cite at least one approved answer for each follow-up question that has one, and
Python's provenance region adds a **Follow-up questions** section tracing each question to the
report sections that cite its answers. Verify lists unanswered or uncited questions.

The authoritative narrative remains editable Markdown. Approval checks required section
order and paragraph citations, then rebuilds the bounded generated provenance region. Verify
rechecks those properties and asks the model about semantic support. Export writes a linked
report and `traceability.json` mapping narrative paragraphs to evidence and source records.
These are project additions to ICM's handoffs, not empirical guarantees from the ICM paper.

## The dashboard

```mermaid
flowchart TD
    UI[Browser: question, stage view, review editor] -->|same-origin local API| HTTP[Loopback Python server]
    HTTP --> Q[Single background worker]
    Q --> RT[Existing Runtime and per-run lock]
    RT --> LG[LangGraph stages and separate review nodes]
    LG <--> DB[SQLite checkpoints]
    LG --> ICM[Declared ICM context and stage contracts]
    LG <--> FILES[Run artifacts, reviews, recordings, report]
    LG -->|live mode only| API[Hugging Face, SerpApi, public source fetches]
    FILES -->|read-only status polling| UI
```

`dashboard/server.py` is a standard-library HTTP server. It imports `Runtime`, `make_run`,
`rerun`, `replay`, and `run_lock` from the pipeline and runs one stage or review transition per
call, so it adds no second research implementation. Automatic mode loops between saved review
gates, which lets a pause request take effect at a boundary. The worker queue has one executor
and at most five active or queued tasks; requests return at once with a job ID, and other runs
can be inspected while a task runs. Per-run file locks keep the dashboard and a terminal command
from changing the same run at once. Progress comes from the saved manifest, review decisions,
file inventory, and job status, polled about every 1.8 seconds; it is not an estimate. The
saved `dashboard.json` holds only the review-mode preference.

`dashboard/static/app.js` renders every record as inert text and uses a small Markdown renderer.
Source HTML never becomes markup and remote images are not loaded. JSON stays authoritative;
Markdown views are regenerated after validated edits. File hashes prevent saving over a
concurrent edit, and a review token stops a stale page from approving a different gate. The
runners on the track are inline SVG. There is no build step, framework, web font, CDN, or
JavaScript package manager.

**Local access.** The API checks the Host header, the Origin of every change, and a random
session token held in memory. Host must be the local address, or one exact name allowed with
`--allow-host` and reached over HTTPS, such as through `tailscale serve`. There is no permissive
CORS. File endpoints serve only selected text and JSON files inside the chosen run, and reject
path traversal and symlink escapes. Keys, SQLite files, environment snapshots, and other
workspace files are never served. The dashboard has no login, so it must not be exposed through
a public tunnel. Jobs live in memory, so a restart resumes nothing and spends nothing on its
own; exactly-once billing for a request in flight is not promised.

The dashboard lives outside `src/research_pipeline/`, so interface changes don't change the
implementation hash or affect saved runs. `tests/test_dashboard.py` covers both demos, edits and
rollback, quote rejection, stale reviews, pausing, duplicate requests, budget failures, replay,
rerun history, secret redaction, file boundaries, and the session and origin checks, without
live calls. `tests/test_relay.cjs` checks the track's state logic with Node.
