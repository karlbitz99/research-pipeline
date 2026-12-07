# Research Relay: local dashboard

The dashboard lets you ask a question, see the six-stage pipeline, inspect evidence,
edit handoffs, approve work, and read the final report. It uses the existing LangGraph
runtime and run directories. It does not introduce a second research implementation.

## Follow the baton

The straight relay track shows six research legs: Scope, Discover, Read, Evidence,
Draft, and Verify. Each leg has its own runner, and the one holding the gold baton is the
actual pending stage, even when you select another stage to inspect its work. The runner
waits at the start of its leg, runs while its stage works, and reaches the next exchange zone
when the work is ready for review. There the next runner reaches back for the baton;
**Approve & pass baton** validates the handoff, and the next runner takes off. Runners who
have finished raise a fist at the zone where they handed over. When a rerun or a search for
more sources returns to an earlier leg, the later runners turn round and jog back to their
starts. Approval brings the track into view so you can watch the pass, then takes you to the
next stage's content, or to the error if the stage failed. Scrolling, clicking, or typing
first keeps you where you are. The finish stays on the track, with the report just below.
Failed work leaves the runner standing with the baton until you resolve the issue. Only a
completed run crosses the finish line, where the whole team celebrates.

The counter shows approved stages, not elapsed time or a research-quality score. A
follow-up reopens Discover, Read, and Evidence, and source recovery reopens Discover and
Read, so the counter drops back. The track says when this happens; earlier approvals stay
saved in the run's `reviews/` folder.
The six legs under the track are also the stage buttons. Select one to inspect its work;
this never moves the baton. All six fit on a phone without sideways scrolling. Your system's
reduced-motion setting stops the runners moving and pulsing: each one simply appears in its
current place and pose, with the written status unchanged. The runners are inline SVG drawn
by `app.js`. No sounds, external fonts, images, or animation libraries are loaded.

## Find your way around

- **Runs** are listed in the sidebar under **On the track**, **Waiting for you**, and
  **Finished**. Switch between **Research** and **Demos & replays**, or search by question.
  A search covers every run. On a phone, **Runs** opens the list.
- **The stage panel** has **Overview**, **Artifacts**, and, when the run is complete,
  **Report**. The review buttons stay at the bottom of the window while work is pending,
  except on very small or short screens.
- **The side column** holds the scoreboard (usable sources, evidence records, and requests
  used against their caps), **Review activity** with what each step used, and **Run details**
  with the run ID, model, tokens, cost, generation, and runtime. It moves below the stage panel on narrower windows.
- **Appearance**, at the foot of the sidebar, offers **Match system**, **Light**, and **Dark**.
  The choice is saved in this browser.
- **How the relay works** opens a five-step guide. Use **Next**, **Back**, or the arrow keys.
- **Clean up history** removes runs you no longer want in the list. See
  [Clean up your history](#clean-up-your-history).

The visual and wording rules are in the [design system](design-system.md).

For front-end state regression checks, run `node --test tests/test_relay.cjs`.
The pytest suite runs these checks automatically when Node is available; Node is not
required to use the dashboard.

The display name is Research Relay. Existing `research` CLI commands, package names,
stage directories, and saved runs keep their identifiers for compatibility.

## Start and stop

From the repository root, after `uv sync --locked --no-editable`:

```sh
# Offline demos and existing run inspection; no credentials needed.
uv run --no-editable python dashboard/server.py

# Live research with the keys and profile already saved in .env.
uv run --env-file .env --no-editable python dashboard/server.py
```

Open **http://127.0.0.1:8765**. Keep the terminal running. Stop with **Ctrl+C**.
If port 8765 is occupied, add `--port 8766` and open the printed address instead.
The server binds only `127.0.0.1`; it is intended for one user on this computer.
To use it from your iPhone over your own private Tailscale network, add `--allow-host`.
See [Use Research Relay from your iPhone](operations.md#use-research-relay-from-your-iphone)
for setup, and read its security note first.

The dashboard reads the same `HF_TOKEN`, `SERPAPI_API_KEY`, `HF_MODEL_ID`, and `HF_PROVIDER`
variables as the CLI. The browser sees only key-presence booleans and the model profile.
Loaded keys do not establish service compatibility or account credit: a successful live
response is still required. New live runs default to the tested setup profile
`Qwen/Qwen3-32B:deepinfra`, SDK provider `auto`, unless environment settings override it.
Existing runs retain their saved settings.

## A guided demonstration

1. Choose **Try demo** under **LangGraph + ICM**. Leave the review checkbox selected.
   A new run appears in the sidebar and pauses at Scope. Its banner identifies it as
   scripted; the fixture cannot answer a new question through fresh research.
2. Inspect Scope's subquestions, queries, and selection criteria. Choose **Edit handoff**
   and change the scoped question or a subquestion in the form, then **Validate & save**.
   An invalid record is rejected, the saved original stays, and your typing is kept so you
   can correct it. Scope and Evidence have forms; **Edit as JSON** opens the file itself.
   Other handoffs open as text.
3. Choose **Approve & pass baton**. The review controls stay at the bottom of the window on
   long handoffs. Discover shows each selected and reserve source with its search snippet.
   Snippets remain discovery metadata; the next stage fetches and extracts the source text.
   To add a reserve, choose **Use this source**. It becomes your pick, marked **Your pick**:
   Read downloads it along with the selected sources, Evidence must quote it, and the Draft
   must cite it. **Move to reserves** takes a selected source off the list. Each click saves
   `02_discover/sources.json`, so the approval records it as your edit. Runs made before
   schema 5 stop reading once coverage is met, so there the buttons only change the order.
4. Approve Discover, then inspect Read's **extracted text**. Paragraph/page markers
   identify passages. The fixture uses synthetic Markdown sources; a real PDF can be
   supplied through the CLI input option or **Add PDF or Markdown** at Read review.
   Read also displays `coverage.json`: usable count, distinct origins, failures, and omissions.
   Each source shows how much text Evidence can use. **Very little text · not counted** marks
   a source with fewer than 1,200 characters in full sentences and shows its opening words, so
   a cookie banner or catalogue page is easy to spot. Runs made before schema 4 show **Very
   little text** under 1,500 characters as a warning only. Demo sources are brief on purpose
   and are never marked. Open a source's text to see which segments go to Evidence. Choose
   **Add to Evidence** on one that was left out; ranking may drop another to make room.
5. Approve Read. Evidence shows each claim, its kind, source ID, segment, exact excerpt,
   explanation, and remaining gaps. Open `evidence.json` to inspect the validated record.
   **Quote found in source · claim not checked** means only that the quoted words appear in
   the cited passage. Claim and quote sit side by side so you can compare them yourself.
   To change the records, choose **Edit handoff**. The form can reword a claim, pick a
   different saved passage, and remove or add records.
6. Approve Evidence. The draft appears on its review page; select a marker such as `[E1]` to
   compare that sentence with its evidence. Approve it to reach Verify. Verify combines
   deterministic citation checks and advisory semantic review. Approve Verify to finish.
7. Completing Verify automatically opens the rendered **Report** tab. Opening an existing
   completed run does the same. Use **Read report** to return after inspecting a stage. Click an evidence citation, follow its source link, and compare
   the quoted passage. The report also links the source library, evidence, and audit.
8. Select **Replay saved responses**. A separate run reproduces the saved report without
   live services. To demonstrate revision history, select a completed stage and **Rerun**
   it. A dialog explains dependent-output invalidation and lets you review the model-call
   cap, search cap, output tokens per reply, and, on schema-7 and later runs, the output-token
   ceiling. Choose **Start stage rerun** to execute.
   Earlier revisions remain under `history/`. Request counts are cumulative across reruns.
   Previous settings are archived before a limit change; the new execution generation
   preserves replay of the active run without changing upstream approvals.

Repeat with **Urban trees & summer heat** to show that the workflow supports two topics.
For a fast automatic demonstration, uncheck **Pause for my review at each stage** before
choosing a demo. Automatic mode still validates each handoff. Its **Pause after current
stage** control waits for the active operation to return and stops before the next approval.

Explain back: What did your Scope edit change downstream? What does an exact excerpt
check prove? What does it leave uncertain? Why does a saved replay differ from fresh research?

## Ask a new question

Choose **New research**, enter a question, pick who the report is for, then **Start research**.
The audience list runs from a curious reader or a middle school student to a researcher or a
policymaker. **Someone else…** lets you describe the reader in your own words. The Draft writes
for that reader.
Arbitrary questions require live mode and both keys. Queries and readable source text
are sent to the configured services; do not put confidential material into a question
unless those services are appropriate for it. See [live setup](live-setup.md).

New runs target **3 usable sources**, with caps of **10 candidates**, **8 distinct processed
sources**, **8 download attempts**, **5 searches**, **8 model requests**, and **4,000 output
tokens per model reply**. Expand **Request limits & usage** to adjust them. The live CLI
uses the same source policy and reply allowance but defaults to 16 model requests.

**Output tokens per reply** covers three research questions: the approved Scope's subquestions
plus any follow-up questions F1, F2…. Evidence and Draft get a third more for each question
beyond three, up to **Output token ceiling** (8,000 by default, at most 16,000); five questions
give 6,667. Scope and Verify keep the set budget. Set the ceiling equal to the per-reply
budget to turn growth off. The scoreboard's **Reply budget** line shows what Evidence and
Draft get now, and **Run details** spells out the rule. Runs made before schema 7 show one
budget for every stage, because their saved runtime sends one. The
low-level `Settings` and offline demo retain a 2,000-token default. Existing runs retain
saved settings. Fixture demos cap their target at two authored sources and explicitly do
not evaluate real origin diversity or research quality.

Discover pools results from all permitted planned queries, deduplicates and ranks them,
then shows selected sources and reserves. Ranking is a visible relevance/domain heuristic;
review it yourself. Read tries every selected source, then uses the reserves in order only to
replace one that fails, until coverage is met. A reserve you add with **Use this source** is
your pick: Evidence must quote at least one passage from it, on top of the usual six, and the
Draft must cite it. If a pick can't be read, Read's coverage notes say so. In a follow-up,
sources already read stay. Runs made before schema 5 stop reading once coverage is met, so
there order decides what gets read and the buttons only change the order. A failed
page consumes a distinct-source slot and its actual download attempts, but does not count
as a usable source. Retries share the download budget. Cached
responses do not consume a new request. See [the exact source policy](source-guardrails.md).

A search-limit note means planned queries were omitted under this run's configured cap.
It is saved discovery metadata, separate from the SerpApi account quota. Raising the cap
and rerunning Discover can execute omitted queries and invalidates dependent outputs. Five
searches can accommodate three initial queries and two later queries; acquisition recovery
and Evidence follow-up compete for the same remaining budget. There is no unlimited loop.

If Read has too few usable sources or insufficient origin diversity, even automatic mode
pauses. Choose **Find replacement sources** for one bounded acquisition recovery round,
**Add PDF or Markdown** for a new copy with an explicit local input, or **Continue with
limited coverage** and enter a reason. It is disabled only when no source has readable text.
The decision is tied to the current source content; changing the handoff requires review
again. Counts and distinct origins do not prove relevance, independence, or truth.

Older runs explain that they use their original runtime and offer **Create guarded copy**. Their original runtime
and files remain available for resume/replay. A guarded copy inherits the approved Scope,
records that provenance, and reuses matching saved responses. New counters start at zero
because it is a separate run. Review the proposed limits, create the copy, then inspect
Discover before approving public downloads. Adding a local document follows the same
copy flow; it never silently changes an original run's snapshotted brief. PDF/Markdown
uploads must be nonempty and at most 10 MB. Live Evidence sends their selected text to the
configured inference provider when you approve Read.

**Model calls and output tokens measure different things.** A run can have unused model
calls while a reply is cut off at its output-token allowance. In that case, the dashboard
diagnoses incomplete JSON from the saved response and reported token usage. It suggests
**Adjust limits & rerun**, which starts a new generation with the larger allowance. A
plain retry of the same request can reuse the same malformed response from the cache.

When both replies were complete but the stage's checks rejected them, the dashboard says so
instead: it shows the tokens each reply used against its budget, so you can see a larger
budget would not help, and each attempt's rejection reason. A Draft that must cite a
reviewer pick or an answered follow-up question, for example, needs usable evidence for it;
fix that at Evidence, then retry.

From schema 8, a Read source whose saved text doesn't match its title and search preview is
marked **Doesn’t match its title · not counted**, with the opening of what was saved. At the
Evidence gate, a pick the model found nothing usable in is listed as set aside with its reason.
The Evidence form's **Your picks with nothing usable** sets one aside by hand, with a reason, or
unticks the model's; approving accepts the list.
The Evidence contract now asks for at most six concise records and exact contiguous
excerpts; remaining coverage gaps must stay visible.

Progress comes from the saved manifest, review decisions, artifact inventory, and actual
background-job status. It is not an estimated percentage or token stream. A short stage
may finish between polls (approximately 1.8 seconds). **Complete** means its handoff was
approved. **Review needed** means generated output is waiting for you. A queued stage has
not yet produced a current handoff. Inaccessible/partial sources and unresolved gaps are
shown in their saved records rather than hidden.

Changing `#run=RUN_ID` in the address bar opens that run, after asking about unsaved edits.
**Review activity** lists every approval with its generation and round. In a live run, each
step also shows what it used: model calls (with retries), tokens and their cost, searches, and
downloads. A step waiting for review, or one that stopped with an error, is listed too. **Used
so far** at the top adds them up. The cost is what Hugging Face reports with each reply.
SerpApi bills by plan, so searches aren't priced unless you add `SERPAPI_COST_PER_SEARCH`
(dollars per search, for example `0.015`) to `.env` and restart the dashboard.

Opening an existing live run does not execute it. Approve, Retry, Rerun, and Start are
explicit actions. The previously verified live run can still require more requests to
reach a report; a successful Scope response alone is not end-to-end live validation.

## Read and correct evidence titles

From schema 9 each evidence card has a **Title**: a short plain-English line saying what its
quote shows, such as "Street trees cut nearby summer air temperatures by about 2°C". The
model writes it at Evidence; it is a summary, not a quote, so the card labels it that way and
nothing checks it against the source text. To change one, choose **Edit handoff** and edit
the record's **Title** field. Saving refuses a title that is empty, longer than one line or
about 12 words, only an ID, the quote copied whole, or one that says the passage has nothing
relevant. A new record you add needs a title too. The approved title follows the ID into the
report ("E3 — title"), the source cards under **Trace claims to sources**, and the citation
inspector, and a follow-up keeps it as approved. Runs made before schema 9 have no titles; their
cards and report show the ID alone, and their evidence form has no title field.

## Correct a quotation failure

Evidence shows how many quotes were found in their cited source segment. A failing card
shows the cited source segment alongside the proposed quote. Inspect the source, choose
**Edit evidence handoff**, correct the quote or remove unsupported evidence and record the
gap, then **Validate & save**. Approval stays disabled while citation errors exist. Exact
matching establishes provenance, not that the claim is true or follows from the excerpt.

If an earlier approval attempt left Evidence marked **Needs attention**, choose **Reopen
Evidence review**. This preserves the failed handoff and error and restores the existing
review gate without model/search calls or approval. It is available only for a saved failed
review checkpoint, not failed generation. The original model response remains unchanged.
See the [worked quotation investigation](evidence-review.md).

When a follow-up or rerun replaces Evidence, the stage shows how many earlier approved
records remain unchanged. Choose **Inspect approved Evidence** to compare the saved
snapshot, or **Restore approved records** to recover it explicitly. Restoration validates
the approved snapshot against current source segments, archives the current candidates,
and keeps new source text and open questions. It does not approve Evidence or make calls.
Review and add any new-source findings yourself. A stale candidate hash or invalid old
citation blocks restoration. See the [follow-up investigation](followup-evidence.md).

## Choose whether to search again after Evidence

Evidence may suggest up to two more searches for the gaps it found. They are listed above the
evidence cards.

- **Approve & pass baton** always goes on to Draft. The suggested searches move to the gaps as
  "Unperformed follow-up suggestion", so they reach the report. Review activity says
  **follow-up skipped** when that was the only change.
- **Search again first** saves this Evidence, returns to Discover once, and runs the searches.
  It appears only while the follow-up round, source slots, and request caps allow it.

This choice is part of the dashboard's approval. An automatic run, and
`research review RUN_ID --approve` on the command line, still run the suggested searches once.
To prevent that, clear **Follow-up searches** in the Evidence form before approving.

## Trace follow-up questions

Each search that **Search again first** runs becomes a follow-up question, numbered F1, F2…
in the order it ran. Each has its own color and symbol: ◆ F1, ▲ F2, ■ F3, ● F4, ★ F5, ⬢ F6.
The F number is always shown next to the mark, so color is never the only cue. The suggested
searches above the evidence cards show the number each would get.

From Discover onward, a **Follow-up questions** panel lists each question with its trail: how
many sources its search found and read, which evidence answers it, and where the draft cites
that evidence. Select a question to follow it. Source cards found for it, evidence that
answers it, and report paragraphs that cite that evidence are highlighted, and a notice says
how many match. **Show everything** clears the selection.

- **Discover and Read:** source cards say **Found for F1** when that search found them.
- **Evidence:** cards say **Answers F1**, and which question their source was found for. The
  model proposes the answers; correct them with the checkboxes under **Answers these follow-up
  questions** in the evidence editor. An unknown ID blocks approval.
- **Draft, report, and PDF:** paragraphs and list items that cite an answer start with its
  mark. The report's **Follow-up questions** section, before the references, lists each
  question with its sources, its answers, and the sections that cite them, or says it is still
  open. References and the citation inspector carry the same marks, and **Save as PDF** keeps
  their colors.
- **Verify** lists a question with no approved answer, or whose answers the report no longer
  cites, as a limitation.

Runs made before schema 6 have no follow-up questions, so the panel doesn't appear.

## Read rendered Markdown

Completed runs open the **Report** tab automatically, including when a run finishes while
its page is open. Headings, paragraphs, lists, and citation links render as a document.
Choose **Show Markdown source** to inspect the saved text and **Show rendered view** to
return. Citation links open the matching Evidence/source artifacts. Open editors are
preserved during polling; completion does not discard unsaved edits.

The current pilot model draft omitted its Markdown line breaks. A reading copy under
`factory/report-presentation.json` repairs whitespace only. The server uses it only when
its source hash matches `report.md` and all non-whitespace characters are identical.
Malformed, stale, or content-changing copies are ignored. The original report and replay
remain intact, including all semantic-review warnings and limitations. The toolbar offers
**Download original** and **Download reading copy** when this formatted copy is available;
ordinary reports use **Download Markdown**. Rendering does not call any research service.

The rendered report, the Draft overview, and the PDF say the engine's notes in everyday words:
"82 segments omitted by lexical context selection" reads as "82 passages were left out to stay
within the model's length limit", **Pipeline audit** reads as **The model's review (advice
only)**, and retrieval timestamps read as dates. Only the display changes; `report.md`,
**Show Markdown source**, the handoff files, and downloads keep the saved wording.
`tests/test_dashboard.py` fails if the engine's wording changes without the dashboard.

Once Verify is approved, Verify and the report toolbar offer **Save as PDF**. It opens the
browser's print window with only the report, in dark ink on white, followed by a short note on
how it was checked. Links to files on this computer (**Saved source text**, **Evidence record**,
the source library) are left out because they can't be opened from a PDF. Choose **Save as PDF** there (in Safari, the **PDF** menu at the bottom).
The browser's own PDF keeps links and any language in the report.
In the iPhone app, **Save as PDF** makes the PDF with the same layout and opens the share sheet;
see [Saving reports](ios.md#saving-reports).
See the [rendering checks](report-rendering-validation.json).

## Follow claims back to sources

The report outline links to the main claim, supporting paragraphs, conclusion, and
references. Select an **E1**-style citation to open a source inspector with the exact excerpt,
source title/URL, source ID, retrieval date, and saved segment. PDF citations include their
page. The inspector's heading gives the evidence title, and pointing at a citation shows it.
Inspect the saved passage at its normalized marker or return directly to the report.
The source cards group cited evidence by source; an unread candidate is never counted as
support. Exact matching and snapshot checks establish provenance, not semantic truth.

The current pilot **editorial revision** is selected by default while its source and
evidence hashes match. **View original report** returns to the original pipeline output;
**Download Markdown** downloads whichever version is selected. The editorial revision has
not received a new model review. Its main claim, supporting analysis, conclusion, references,
and evidence table were written from approved records without more API calls. See
[report quality and traceability](report-quality.md).

## How the layers connect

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

- **ICM behavior:** identity, routing, stage contracts, scoped reference/working inputs,
  authoritative file handoffs, and inspectable edits.
- **LangGraph behavior:** state, nodes, edges, conditional follow-up, interrupts, and
  checkpointed resumption. Generation and review remain separate nodes.
- **Project additions:** this browser interface, HTTP session protections, the worker
  queue, request caps, typed records, validators, provenance, replay, and exports.

`dashboard/server.py` imports `Runtime`, `make_run`, `rerun`, `replay`, and `run_lock`.
It invokes one stage/review transition per call. Automatic mode loops between saved review
gates, allowing a pause request to take effect at a boundary. The worker queue has one
executor and at most five active/queued tasks. Requests return immediately with a job ID.
Another run can be inspected while a task runs. Per-run filesystem locks also prevent
simultaneous CLI mutation. Saved `dashboard.json` contains only the review-mode preference.

`dashboard/static/app.js` polls the API, renders records as inert text, and uses a small
Markdown renderer. Source HTML never becomes executable markup and remote images are not
loaded. JSON stays authoritative; Markdown views regenerate after validated edits. File
hashes prevent saving over concurrent edits. A review token prevents a stale browser from
approving a different gate. Unsaved editor content is preserved during polling.

The dashboard lives outside `src/research_pipeline/` so interface-only changes do not
change the core implementation hash and invalidate existing research replay recordings.
It adds no package dependencies, build step, frontend CDN, or JavaScript package manager.

## Clean up your history

**Clean up history**, at the foot of the sidebar, lists every run with a checkbox. Pick runs
one by one, or use **Finished demos & replays**, **All finished**, or **None**, then choose
**Remove**. **Run details** on a run's page has the same option as **Remove from history…**.

Removing moves the whole run folder to `runs/.trash/`, inside this project and still covered
by `.gitignore`. A removed run leaves the sidebar, the CLI, and replay, but nothing in it
changes. **Restore** puts it back as it was. **Delete removed runs permanently…** asks once
more, then erases the removed folders from this computer; that can't be undone. You can
also empty `runs/.trash/` yourself while the dashboard is stopped.

Some runs are kept back, with the reason shown in the dialog:

- A run with a task running or queued, or one a terminal command is using.
- A run that an unfinished replay still reads. Remove the replay at the same time and both go.

A guarded copy or an upgrade copies what it needs when it is created, so removing the run it
came from does not affect it. Its **Copied from** line keeps the old run ID.

## Local access and recovery

The HTTP API checks Host, Origin for mutations, and a random in-memory session token.
Host must be the local address, or a name you allowed with `--allow-host` (an exact name
reached over HTTPS, such as through `tailscale serve`).
It provides no permissive CORS access. Artifact endpoints allow only selected text/JSON
files inside the chosen run; traversal and symlink escapes are rejected. Credentials,
SQLite files, environment snapshots, and unrelated workspace files are not served.
These controls support local use; do not expose this server through a public tunnel.

Jobs and their creation-request deduplication IDs are in memory. Run files, preferences,
review snapshots, and SQLite checkpoints persist. A server restart does not automatically
resume unfinished work or spend live requests. Reopen the page to get a new session token,
select the saved run, then approve its pending review or retry an interrupted execution.
An in-flight external request may have been charged before interruption; exactly-once
billing is not promised. Avoid starting the same new question again after a server restart
without checking the saved-run list first.

## Troubleshooting and verification

| Symptom | Action |
| --- | --- |
| Start research disabled | Launch with `--env-file .env`; both keys must be present. Demos still work. |
| Reload session error after restarting | Reload the browser page; the token changes on every server start. |
| Handoff changed while editing | Reload that artifact, reapply the edit, then save. |
| Model request cap exhausted | Inspect the used count, then choose Rerun and deliberately increase the model request cap. |
| JSON cut off at output limit | Choose Adjust limits & rerun; review the suggested larger output allowance. More model calls alone cannot lengthen a reply. |
| Access denied (403) | The site refused automated access. Read can try reserves. Add an accessible source or local document; repeated automatic retries are avoided. |
| Downloaded · N/M segments selected | Extraction succeeded; context selection omitted some segments. Open the text to see which, and add any that matter. |
| Coverage needs a decision | Find replacements, add a PDF/Markdown document, or accept limited coverage with a reason. No readable text blocks Evidence. |
| Search request limit note | This is saved discovery metadata. Inspect omitted queries and the cap; rerun Discover with a higher cap if needed. Downstream outputs will be invalidated. |
| Pausing takes time | An active request finishes first; pause stops before the next approval. |
| Run is busy | Wait for its dashboard job or terminal command to release the per-run lock. |
| Artifact not available | Some binary/large/private files are intentionally excluded; inspect the run directory locally. |
| Markdown feature looks plain | Preview supports basic headings, prose, lists, quotes, code, tables, and links. Use Obsidian for richer rendering. |

Run the automated checks:

```sh
uv run --no-editable pytest
uv run --no-editable ruff check .
node --check dashboard/static/app.js  # optional developer syntax check; Node is not a runtime dependency
```

Dashboard tests exercise both demos, guided edits and rollback, exact-excerpt rejection,
stale reviews, pause behavior, duplicate requests, budget failure, replay, rerun history,
secret redaction, artifact boundaries, and HTTP session/origin checks. They do not call
live APIs. Some sandboxes require permission to bind the temporary localhost test server.

Browser acceptance: create a guided demo; edit/save/approve Scope; advance through all
six stages; inspect a report citation and source; replay; run the other demo automatically;
open the architecture guide; inspect an existing live run without advancing it; verify
the narrow-screen layout and both appearances. Live runs have since been completed through the dashboard; see the
[validation record](validation.md) for what they do and don't show.

The [source guardrail record](source-guardrails-validation.json) covers replacement, coverage,
upload, and compatibility checks. The earlier [validation record](dashboard-validation.json) captures the completed offline and
browser checks, local demo IDs, and unchanged live-run hashes.

## Automatic reports in new runs

Every new run shows **Structured report** under **Run details**. Evidence selects saved passage IDs, so
Python copies exact quotations and keeps previously approved records during follow-up.
Draft uses structured fields; Python renders the main claim, supporting paragraphs,
conclusion, references, and source trail. No separate editorial revision is needed.
Reviewers may edit the narrative of `draft.md`; its generated references/trail region is
rebuilt from the approved records. Invalid structure or citations block approval while
keeping the dashboard handoff editable. The report opens in the rendered reader on completion.
`traceability.json` is also available in the run's files and manifest-linked artifact list.

Older schema-2 runs retain their saved report generator. **Create automated copy** starts
a new run with approved Scope and matching cached responses. Evidence/Draft may require
new live inference because their prompts and schemas changed. See [report quality](report-quality.md).
