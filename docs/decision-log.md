# Architecture decisions

| Decision | Reason | Tradeoff |
| --- | --- | --- |
| LangGraph plus ICM | Get durable execution and review pauses from a framework while making context and handoffs visible | More code than filesystem-only ICM |
| Local CLI first, then local dashboard | Establish inspectable workflow and evidence before adding a browser interface | Two entry points share the same runtime and checkpoints |
| Python 3.11 and uv lock | Familiar ecosystem with a repeatable environment | Python minor version intentionally constrained |
| One role at a time | Make stage behavior easy to inspect | No concurrent agent collaboration |
| Separate review nodes | Interrupt resume cannot repeat prior generation inside that node | More explicit graph nodes |
| JSON records, Markdown prose | Validate machine inputs while keeping narrative editable | Generated views must be distinguished from handoffs |
| SQLite for control state | Persist progress between terminal invocations | Single-user local storage |
| Public fetcher with pinned addresses | Bound source access and reject private-network redirects | Some websites and nonstandard ports are unsupported |
| BM25 word ranking with one shared text budget | Explainable, deterministic, and no new dependency | Passages in different words are still missed |
| One acquisition recovery and one Evidence follow-up, sharing small caps | Recover inaccessible sources without endless searching | Recovery can consume the remaining search budget |
| Scripted synthetic fixtures | Teach and test without keys or claimed live research | Offline runs cannot establish model quality |
| Strict response replay | Fail visibly when evidence of a prior response is missing | Requires preserving recordings and review snapshots |
| Obsidian-compatible Markdown | Optional navigable notes with no proprietary storage | Graphify and hosted interfaces remain future work |

The initial model/provider pair is a configurable documented example, not a permanent
availability guarantee. Live scope checks compatibility and refuses silent fallback.

On 1 December 2026, Hugging Face's public catalog listed DeepInfra for Qwen/Qwen3-32B,
but the older provider-specific SDK route returned HTTP 400 (model not supported).
The authenticated unified-router catalog advertised the model with DeepInfra and schema
support. The setup profile therefore uses SDK provider `auto` and model
`Qwen/Qwen3-32B:deepinfra`: the router suffix pins the actual provider explicitly.
Saved offline examples retain their original settings and remain reproducible. Catalog
availability still requires an authenticated structured-response test before verification.

The local dashboard was added on 1 December at the user's request to visualize stage
progress and ask arbitrary questions. It uses a standard-library loopback server and
buildless browser interface, keeping keys on the server and the existing runtime unchanged.
See [dashboard design and walkthrough](dashboard.md).

A live pilot question exposed a second, separate limit: Evidence attempted to emit
too many records and both JSON responses were cut off at 2,000 output tokens, with only
3 of 8 model requests used. The dashboard now defaults to 4,000 output tokens, diagnoses
saved truncations, and offers explicit limit changes on a stage rerun. The Evidence
contract asks for six concise records with contiguous exact quotations. That fix changed context and dashboard configuration without changing the core runtime.
The later source guardrails below introduce a new core version while preserving old replay. New dashboard runs use a five-search
cap, covering three planned initial queries plus two possible follow-ups; prior omission
notes remain honest records of what was skipped. No model switch was required by this diagnosis.

Future work should follow an observed need: better retrieval, independent semantic review,
OCR, Graphify export, or a hosted interface. Avoid adding them merely to make the project
look more agentic. First measure where the current workflow fails the research task.

Source guardrails were added after a second pilot run had two HTTP 403 sources and
one readable blog. A selected-source cap of three left no replacement capacity, and
"partial" did not distinguish failed extraction from successful context selection.
The new default targets three usable sources while separately bounding ten candidates,
eight processed sources, and eight download attempts. All planned queries can contribute
reserves. Selective transient retries and cached access denials bound repeated work.

Coverage is an explicit JSON handoff, with a review gate before Evidence. Source count,
exact duplicate removal, and distinct origins are inexpensive checks; they do not measure
research completeness or independence. Limited continuation requires a reason, while
zero usable documents cannot proceed. One acquisition recovery round is separate from
one semantic Evidence follow-up; both share existing search/download limits.

The new schema changes graph routing and source records, so silently resuming old
checkpoints with it would break provenance and replay. A trusted bundled version-1 runtime
and contracts preserve known old runs; a hash check prevents selecting arbitrary code.
A reviewer can create a new guarded copy inheriting validated Scope and saved responses.
Document addition uses this same explicit derivation instead of rewriting a saved brief.
This costs additional compatibility code but keeps the learning history reviewable.

A guarded run next exposed citation failures after successful acquisition: a missing word
in E3 and an unsupported stitched quotation in E6. Source count is insufficient to establish
valid evidence. Dashboard validation now shows the original source segment, preflights
approval, and distinguishes failed review from failed generation. An explicit reopen action
archives a saved failed review and restores editing without repeating inference. Exact
matching remains strict; unsupported items require removal or further evidence. Core code,
provider recordings, and source text remain unchanged. See [the incident](evidence-review.md).

The following Evidence pass revealed that a saved approval is not automatically model
context: the contract declared the plan, current documents, and coverage, and omitted
prior reviewed Evidence. A fresh full candidate set reintroduced altered quotations and
broader claims. The dashboard now shows record drift and offers explicit restoration from
an integrity-checked approval, revalidated against current selected segments. New candidates
are archived rather than silently replaced without history. Core replay behavior remains
unchanged. Carrying an approved ledger forward and selecting deterministic passage IDs is
a separate future schema/runtime change, not claimed by this recovery control. See the
[follow-up investigation](followup-evidence.md).

The user requested an explicit report argument and stronger source tracing. A report inspector
now exposes the approved claim, exact quote, original URL, snapshot date, and page/normalized
segment, with checks against the reviewed full source text. The pilot narrative was
revised as a separately labeled editorial artifact, bound to its original report and source
hashes. Keeping it separate preserves original model output and deterministic replay. Draft
and Verify contracts now require a qualified main claim, supporting paragraphs, conclusion,
and bibliographic references for future attempts. These are quality expectations and
mechanical provenance checks, not proof that a claim follows from an excerpt.

## Automatic report contract, 1 December 2026

The user requested the revised report structure and source traceability as defaults for
all new runs. Schema 3 replaces free-form model Markdown with typed composition fields
and deterministic rendering. Python builds references and exact evidence trails from saved
records; it validates structure and paragraph citations before approval and export. The
model remains responsible for interpretation, synthesis, and advisory semantic review.

Evidence now selects code-generated passage IDs instead of producing quotation strings.
Follow-up carries the approved ledger forward from a checked snapshot. These changes address
the two earlier incidents without weakening exact matching or silently correcting meaning.
Unknown references receive one bounded feedback retry; there is no added normal model call.
No evidence yields an explicit unanswered report, without fabricated citations.

The previous schema-2 implementation and workspace contracts are bundled byte-for-byte
with a trusted hash, alongside schema 1. Existing checkpoints/replays retain their original
behavior. An explicit new copy uses schema 3; rerunning an old run keeps the old generator.
These are engineering additions to the ICM adaptation. They do not guarantee source quality,
semantic support, exhaustive research, or agreement between independent sources.

## Source ranking, thin pages, and text selection, 2 December 2026

A live user-test run showed three source problems. A follow-up ranked its own new finds behind
old reserves. A cookie banner counted as a usable source. Most source text never reached the
model: of 11 passages labelled by hand as bearing on the question, it saw 4.

Schema 4 ranks follow-up finds by the query that found them, counts only sources with enough
full sentences, and ranks text with BM25 under one budget shared by all sources. On the same
saved run, 8 of the 11 labelled passages now fit in the prompt, within the same limit. That is
one run with one set of labels, so it shows direction, not general performance.

Three choices differ from the first design:

- **Copies of one work are fallbacks behind their original.** Ranking them last let an open copy
  fall out of the pool while the blocked original stayed in.
- **No word stemming.** It made no difference at the size used, and was no better at smaller ones.
  Ignoring common question words ("how", "they", "that") mattered much more.
- **The even share adapts to the number of sources** instead of being a fixed 2,500 characters.

The schema-3 runtime and contracts are bundled byte for byte as `legacy/v3`. Errors from a
bundled runtime are now translated, so the dashboard shows their real message. Checking each
draft sentence against its quotes is planned separately and needs a paid test first. See the
[core fixes plan](core-fixes-plan.md).

## Reviewer picks are read and used, 3 December 2026

A reviewer chose a reserve at Discover and expected it to be added to the three default
sources. Read stopped once three sources had text, so the pick pushed one of the defaults out,
and nothing made Evidence or the Draft use it.

Schema 5 reads every selected source and uses reserves only to replace failures. A reserve the
reviewer adds is marked `reviewer_pick`. Evidence must quote each pick, with one more passage
allowed for each, and the Draft must cite it. Python checks both and asks the model once more
before the stage fails.

- **Only picks are required.** Requiring every default source would force weak, word-matched
  pages into the report. The reviewer can still drop a default with **Move to reserves**.
- **A pick that can't be read is reported, not replaced.** Another reserve is not what the
  reviewer chose.
- **A required quote is not strong evidence.** The reviewer still judges it at Evidence review
  and can remove it there.

The schema-4 runtime and contracts are bundled byte for byte as `legacy/v4`, so saved schema-4
runs and the published examples keep their behavior.

## Approving Evidence goes forward, 3 December 2026

In a live run, approving Evidence sent the run back to Discover because the model had suggested
two more searches. The notice sat below the evidence cards, and the button did not say which way
the baton would go. Approving should mean moving on.

Approval in the dashboard now always goes to Draft and lists the suggested searches as gaps. The
follow-up remains as **Search again first**, because it is the pipeline's one model-proposed
action and can fill real gaps. The change is in the dashboard, not the graph, so existing runs
keep the same implementation hash. The cost is that automatic and command-line runs behave
differently and still follow up on their own.

## Follow-up questions are traced to the report, 4 December 2026

When Evidence raised new questions and the reviewer chose **Search again first**, the second
round's sources and quotes joined the first round's with nothing to show which question they
were for. A reader of the report couldn't tell whether a follow-up question had been answered.

Schema 6 numbers each follow-up search F1, F2… and keeps the list with the source inventory.
Python marks the sources each search found. The model says which follow-up questions each
selected passage answers, and Python rejects an ID that doesn't exist. The Draft must cite at
least one answer for each question that has one. The report gains a **Follow-up questions**
section before the references: for each question, the sources found and read, the evidence
that answers it, and the report sections that cite it, or a plain statement that it is still
open. Verify lists open questions as limitations.

- **The question is the search query.** Evidence proposes searches, not separate questions, so
  the query text is what the reader sees. A reviewer who wants a clearer wording can edit it in
  the Evidence form before choosing **Search again first**.
- **Answers are the model's judgment, and the reviewer can correct them.** A source found for
  F1 may answer F2, and an earlier source may answer F1, so "found for" is not "answers". The
  Evidence editor has a checkbox for each question.
- **Each question has a symbol as well as a color** (◆ ▲ ■ ● ★ ⬢) and always shows its F
  number, so the trail survives colorblindness, dark mode, and black-and-white printing. A
  round runs at most two searches and a run has one follow-up round by default, so six marks
  leave room; the inventory refuses a seventh.
- **The initial subquestions are not traced this way.** They already shape every stage; this is
  for the questions a review raises partway through.

The schema-5 runtime and contracts are bundled byte for byte as `legacy/v5`, so saved schema-5
runs keep their behavior. The demo fixtures now include one source that only a follow-up
search finds, so the offline demos can show the trail.

## Reply budget grows with the research questions

`max_output_tokens` is the budget for one model reply, sized for three research questions
(`BASE_QUESTIONS`). Evidence and Draft get the same share again for each question beyond three:
the approved Scope's subquestions plus follow-up questions F1, F2… (`output_token_budget` in
`models.py`), up to `output_token_ceiling` (default 8,000; `--output-token-ceiling`, or the
dashboard's **Output token ceiling**). A ceiling equal to the per-reply budget turns growth off.
Scope, Discover, Read and Verify keep the set budget.

- **Worked out when a stage calls the model, not when the run is created.** Follow-up questions
  are numbered partway through a run, and a reviewer can edit the subquestions at Scope, so the
  count at creation would be wrong. The count comes from approved files, which `check_upstream`
  keeps unchanged, so replay sends the same `max_tokens` and hits its recordings.
- **The dashboard shows the effective budget** (scoreboard and Run details) and tells a reply cut
  off at the budget apart from a complete reply that the stage's checks rejected. A larger budget
  fixes only the first.

The schema-6 runtime and contracts are bundled byte for byte as `legacy/v6`; new runs are
schema 7. A schema-6 run sends one budget at every stage and refuses a ceiling on rerun.

## A reviewer pick with no real content is caught at Read and Evidence, 4 December 2026

In a live run the reviewer picked a CIA Reading Room result titled "Notes on 'Some causes of
rising mortality in …'". Read saved 7,214 characters that never mention mortality: the site
redirected the download from the document's address to the Reading Room's home page, which held
no link to the report.
Evidence had to quote every pick, so the model quoted the home page with the claim "No relevant
information … found" and tagged it as answering both follow-up questions. The reviewer approved
it. The Draft then had to cite that non-answer twice over and failed both attempts, the second
by writing `[E8]` into its prose. Tokens were not the cause.

- **Read checks that saved text bears on its own title and search preview.** A search result's
  title and preview describe the page the search engine saw. Saved text that holds fewer than a
  third of their distinctive words, with at least six to go on, is `quality: off_topic`: kept
  for Evidence, not counted toward coverage, and named in the coverage issues and the Read
  review. Every live page saved so far matched 70% or more of its words; the home page matched
  4 of 19. It is a general check, not a rule for one site, and it also catches login walls and
  pages that only link to the real file. Read does not follow such links: a link chosen from an
  untrusted page would let that page steer downloads and spend the fetch budget, and this page
  had no link to follow. The reviewer can add the real document to a guarded copy instead.
- **An off-topic pick doesn't bind.** Evidence need not quote it and the Draft need not cite it,
  because the coverage issues have already told the reviewer, and the limitation reaches the
  report.
- **Evidence can release a pick, with a reason, instead of quoting a non-answer.** The forced
  quote was the root of the failure: the model had no honest way to say a pick held nothing. It
  can now list a named pick in `unusable_picks` with the reason. Python records it in
  `evidence.json` as a `released_picks` entry marked `by: model`; approving the review accepts
  it, the Draft need not cite that pick, and Verify lists the reason with the report's
  limitations. A reviewer can add or remove one in the Evidence form.
- **A non-answer is never evidence.** A claim that the passage has nothing relevant is rejected
  when the model selects it (it gets one retry, with the release as the way out) and when the
  reviewer approves. Rejecting it outright, rather than only stripping its `answers`, also stops
  it from standing in for a pick's quote, which would leave the Draft citing a non-answer. The
  phrases are deliberately narrow (`NON_ANSWER` in `reporting.py`): they look for "no relevant
  information" or "the passage does not address", so a finding that something is absent, such
  as statistics that leave out early births, still passes.
- **Approval requires each binding pick to be quoted or released.** Before, deleting a pick's
  quote quietly dropped the Draft's duty to cite it. Now dropping a pick always leaves a reason
  in the approved, hashed handoff.

The release, not a flag on the item, is what keeps provenance strict: no requirement is waived
without a recorded, human-approved reason, nothing weaker than a real quote is cited, and the
exact-excerpt checks are unchanged. A flag alone would still have left the Draft citing a
non-answer for the pick.

A Draft retry now ends by restating that evidence IDs go only in `evidence_ids`, since fixing
one rejection is when a reply most often breaks that rule.

The schema-7 runtime and contracts are bundled byte for byte as `legacy/v7`; new runs are
schema 8. The run that prompted this was made with the schema-6 runtime and keeps it.

## Evidence records get plain-English titles, 7 December 2026

A reviewer reading E1, E2 … E8 in the report or the Evidence review had to open each record to
remember what it showed. Each record now carries a `title`: one line of plain English, about 12
words, saying what its quote shows, such as "Street trees cut nearby summer air temperatures by
about 2°C". It appears beside the ID as "E3 — title".

- **The model writes the title; Python still owns IDs and quotes.** The title is one more field
  in each `EvidenceSelection`, so it costs no extra call. `resolve_selections` stores it on the
  record next to the ID and exact quote it assigns. Generating titles in Python from the claim
  would only restate the claim, and asking a second call would spend budget for a label.
- **It is a summary, so it is labeled as one and never matched against the source.** The
  exact-excerpt checks still apply to the quote alone and are unchanged. Instead, Python checks
  the title at selection and again at approval: non-empty, one line, at most 16 words and 120
  characters, not only an identifier, and not the quote copied whole. Sharing a phrase with the
  quote is allowed, since a fair summary often does; copying counts only when the whole quote
  makes up most of the title. A title that says the passage has nothing relevant is caught by
  the same `NON_ANSWER` rule as the claim, so a non-answer can't hide in a title.
- **The reviewer can correct it, and the approved wording is what readers see.** An edited title
  is hashed with `evidence.json` at approval and reaches `evidence.md`, the report's evidence
  trail and follow-up lines, `traceability.json`, and the dashboard. A follow-up carries
  approved records forward unchanged, titles included.
- **The bare ID stays the anchor.** `evidence.md` keeps `## E3` as its heading, with the title on
  the line below, because the report links to `evidence.md#e3`. The report's evidence trail
  heads each record "E3 — title", since nothing links to those headings.
- **Older runs are left as they were.** Records made before schema 9 have no title, and every
  view shows their ID alone. Restoring approved Evidence in the dashboard now writes back only
  the fields the saved records have, because schema 8's model refuses a field it doesn't know.

The schema-8 runtime and contracts are bundled byte for byte as `legacy/v8`; new runs are
schema 9.
