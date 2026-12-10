# Using the dashboard

The dashboard is a page in your browser for running Research Relay. You can ask a question,
watch the six stages, review and edit each handoff, approve it, and read the finished report.
It drives the same pipeline and run folders as the command line. How it is built is described
in [architecture](architecture.md#the-dashboard); its visual and wording rules are in the
[design system](design-system.md).

![A Read review: the relay track, the stage panel, and the scoreboard](images/dashboard-review.png)

## Start and stop

`./scripts/start.sh` sets everything up and starts the dashboard in one step. It loads `.env`
when that file holds both keys; add `--offline` to start without them. To start it by hand,
from the project folder, after `uv sync --locked --no-editable`:

```sh
# Offline demos and saved runs; no keys needed.
uv run --no-editable python dashboard/server.py

# Live research with the keys saved in .env.
uv run --env-file .env --no-editable python dashboard/server.py
```

Open **http://127.0.0.1:8765** and keep the terminal running. Stop with **Ctrl+C**. If port 8765
is taken, add `--port 8766` and open the address it prints. The server only listens on
`127.0.0.1` and is meant for one person on this computer. To open it from your iPhone, see
[Use the dashboard from your iPhone](phone-remote.md).

The dashboard reads the same `HF_TOKEN`, `SERPAPI_API_KEY`, `HF_MODEL_ID`, and `HF_PROVIDER`
settings as the command line. The browser only learns whether each key is set, and the model
name. New live runs use `Qwen/Qwen3-32B:deepinfra` with provider `auto` unless your settings
say otherwise. A key being set doesn't show that the account has credit; the first live reply
does.

## Find your way around

**The track.** Six runners stand for the six stages: Scope, Discover, Read, Evidence, Draft, and
Verify. The one holding the gold baton is the stage that has the work. A runner runs while its
stage works and waits at the exchange zone when the work is ready for review. **Approve & pass
baton** checks the handoff and the next runner takes off. If a rerun or a search for more
sources goes back to an earlier stage, the later runners jog back to their starts. A failed
stage leaves its runner standing with the baton. Only a finished run crosses the finish line.

The counter shows approved stages, not time or quality. It drops back when a follow-up reopens
Discover, Read, and Evidence, or source recovery reopens Discover and Read. Earlier approvals
stay saved in the run's `reviews/` folder. After an approval, the page scrolls to the next
review or error, unless you scroll, click, or type first. Your system's reduced-motion setting
stops the runners moving.

**The rest of the page:**

- **Runs** are in the sidebar under **On the track**, **Waiting for you**, and **Finished**.
  Switch between **Research** and **Demos & replays**, or search every run by its question. On a
  phone, **Runs** opens the list.
- **The six legs** under the track are also stage buttons. Selecting one shows its work and
  never moves the baton.
- **The stage panel** has **Overview**, **Artifacts**, and, once the run is complete, **Report**.
  The review buttons stay at the bottom of the window while work is waiting for you.
- **ICM architecture and inputs** opens first in each stage's **Artifacts** tab. It shows the
  stage's five context layers, from `IDENTITY.md` (layer 0) to the run's own files (layer 4), and
  where each one went: the system message, a separate message marked untrusted, or Python only.
  Expand a layer to read it. Below is the contract's Inputs table; select a file to open it. A
  stage that has run shows the copy frozen on its first attempt, so it is exactly what the stage
  received, even if the contract has changed since. A stage that hasn't run shows the live
  contract. Discover and Read are marked as making no model call.
- **The side column** holds the scoreboard (usable sources, evidence records, and requests used
  against their caps), **Review activity**, and **Run details**. On narrower windows it moves
  below the stage panel.
- **Appearance**, at the foot of the sidebar, offers **Match system**, **Light**, and **Dark**.
- **How the relay works** opens a five-step guide.
- **The address** ends in `#run=RUN_ID`, so you can bookmark a run or open one by its ID.

## Try a demo

The demos run the real workflow with scripted answers and made-up sources. They need no keys
and make no outside calls, but they can't research a new question.

1. Under **Practice laps**, choose **Try demo** on **LangGraph + ICM**. Leave **Pause for my review
   at each stage** checked. The run pauses at Scope, with a banner saying it is scripted.
2. **Scope.** Read the subquestions, searches, and selection criteria. Choose **Edit handoff**,
   change the question or a subquestion, then **Validate & save**. An invalid edit is rejected,
   the saved file stays as it was, and your typing is kept so you can fix it. Scope and Evidence
   open as forms; **Edit as JSON** opens the file itself. Other handoffs open as text. Then
   choose **Approve & pass baton**.
3. **Discover.** Each selected and reserve source is listed with its search snippet. The snippet
   is only what the search engine showed; Read fetches the real text. **Use this source** adds a
   reserve as **Your pick**: Read downloads it along with the selected sources, Evidence must
   quote it, and the Draft must cite it. **Move to reserves** takes a selected source off the
   list. Each click saves `02_discover/sources.json`, so the approval records it as your edit.
4. **Read.** Open a source's **extracted text**. Markers such as `p1-b2` identify passages. Read
   also shows `coverage.json`: how many sources are usable, how many different sites they come
   from, and what failed. Each source shows how much text Evidence can use, and which segments
   were sent or left out. Choose **Add to Evidence** on a segment that was left out; another may
   drop out to make room. **Add PDF or Markdown** adds your own document in a guarded copy of
   the run.
5. **Evidence.** Each card shows the evidence title, the claim, its kind, the source, the
   segment, the exact quote, and an explanation, plus the gaps that remain. **Quote found in
   source · claim not checked** means only that the quoted words appear in the cited passage, so
   claim and quote sit side by side for you to compare. **Edit handoff** opens a form where you can
   reword a claim, correct a title, pick a different saved passage, or remove and add records.
6. **Draft.** Select a marker such as `[E1]` to compare a sentence with its evidence. You can
   edit the prose of `draft.md`; the references and evidence trail at the end are rebuilt from
   the approved records.
7. **Verify.** It combines Python's citation checks with the model's review, which is advice
   only. **Approve & finish** completes the run and opens the **Report** tab.
8. **Replay and rerun.** **Replay saved responses** rebuilds the report in a separate run with
   no outside calls. To show revision history, select a finished stage and choose **Rerun**. The
   dialog explains which later outputs are cleared and lets you change the request caps and
   output-token limits before **Start stage rerun**. Earlier versions stay under `history/`, and
   request counts add up across reruns.

Repeat with **Urban trees & summer heat** to show a second topic. For a quick automatic run,
uncheck **Pause for my review at each stage** before choosing a demo. Automatic mode still
checks every handoff, and **Pause after current stage** stops it before the next approval.

## Ask a new question

Choose **New research**, enter a question, choose who the report is for, then **Start
research**. The audiences run from a curious reader or a middle school student to a researcher
or a policymaker, and **Someone else…** lets you describe the reader yourself. The Draft writes
for that reader.

New questions need live mode and both keys. Your question and the readable source text are
sent to Hugging Face and SerpApi, so don't include anything confidential that shouldn't go to
those services. See [live setup](live-setup.md).

New runs aim for **3 usable sources**, with caps of **10 candidates**, **8 sources processed**,
**8 download attempts**, **5 searches**, **8 model requests**, and **4,000 output tokens per
reply**. Expand **Request limits & usage** to change them. Evidence and Draft get more output
tokens when there are more than three research questions, up to **Output token ceiling**; the
scoreboard's **Reply budget** line shows what they get now. The rule is explained under
[Reply budget](operations.md#reply-budget).

Discover pools the results of all planned searches, removes duplicates, ranks them, and shows
the selected sources and reserves. The ranking is a visible rule of thumb, so check it. Read
tries every selected source, then uses reserves in order only to replace one that fails. A
failed page still uses up a source slot and its download attempts. See
[source guardrails](source-guardrails.md) for the full policy.

A **search limit** note means some planned searches were skipped because of this run's search
cap, not your SerpApi quota. Rerunning Discover with a higher cap runs them and clears the later
stages. Source recovery and the Evidence follow-up share the same remaining searches.

Opening a saved live run doesn't run anything. Approve, Retry, Rerun, and Start are always
your own actions.

## When Read finds too few sources

If Read has too few usable sources, or they all come from one site, the run pauses even in
automatic mode. You have three choices:

- **Find replacement sources** runs one more round of searching and downloading.
- **Add PDF or Markdown** creates a guarded copy of the run with your document added. The copy
  inherits the approved Scope and saved responses; the original run is unchanged. Files must
  not be empty and can be up to 10 MB.
- **Continue with limited coverage** goes on with what you have. You must give a reason. It is
  disabled only when no source has readable text.

Read marks a web page **Very little text · not counted** when it has fewer than 1,200 characters
in full sentences, and shows its opening words, so a cookie banner or catalogue page is easy to
spot. It marks a page **Doesn’t match its title · not counted** when the saved text has little in
common with its title and search preview, which usually means the site saved its home page
instead of the document. Both stay available to Evidence; they just don't count. Your own
documents and the demo sources are never marked.

## Correct the evidence

**Titles.** Each evidence card has a short plain-English title, such as "Street trees cut nearby
summer air temperatures by about 2°C". The model writes it; it is a summary, not a quote, and
nothing checks it against the source. Edit it in the record's **Title** field. Saving refuses a
title that is empty, longer than about 12 words or one line, only an ID, the whole quote, or a
statement that the passage has nothing relevant. The approved title appears next to the ID
("E3 — title") in the report, the source cards, and the citation inspector.

**Quotes that don't match.** Evidence shows how many quotes were found in their cited segment.
A failing card shows the cited segment next to the proposed quote. Choose **Edit evidence
handoff**, correct the quote or remove the item and record the gap, then **Validate & save**.
Approval stays disabled while any quote fails. If an earlier approval left Evidence marked
**Needs attention**, choose **Reopen Evidence review**. It restores the review without any
model or search calls.

**Your picks with nothing usable.** If the model found nothing relevant in a source you picked,
it lists the pick as set aside, with its reason. In the Evidence form, **Your picks with
nothing usable** lets you set one aside yourself, with a reason, or untick the model's.
Approving accepts the list. A claim that a passage has nothing relevant is never accepted as
evidence.

**After a follow-up or rerun.** When Evidence is replaced, the stage shows how many earlier
approved records are unchanged. **Inspect approved Evidence** shows the saved approval, and
**Restore approved records** brings it back after checking it against the current source text.
Restoring makes no calls and doesn't approve anything.

## Search again after Evidence

Evidence may suggest up to two more searches for the gaps it found. They are listed above the
evidence cards.

- **Approve & pass baton** always goes on to Draft. The suggested searches become gaps marked
  "Unperformed follow-up suggestion", so they reach the report.
- **Search again first** saves this Evidence, goes back to Discover once, and runs the
  searches. It appears only while the follow-up round and request caps allow it.

This choice exists only in the dashboard. An automatic run, and `research review RUN_ID
--approve` on the command line, still run the suggested searches once. To prevent that, clear
**Follow-up searches** in the Evidence form before approving.

## Follow-up questions

Each search that **Search again first** runs becomes a follow-up question, numbered F1, F2… Each
has a color and a symbol, ◆ F1, ▲ F2, ■ F3, ● F4, ★ F5, ⬢ F6, always shown with its number so
color is never the only cue.

From Discover on, a **Follow-up questions** panel lists each question with its trail: how many
sources its search found and read, which evidence answers it, and where the draft cites that
evidence. Select a question to highlight its sources, evidence, and report paragraphs; **Show
everything** clears the selection.

- **Discover and Read:** source cards say **Found for F1**.
- **Evidence:** cards say **Answers F1**. The model proposes the answers; correct them with the
  checkboxes under **Answers these follow-up questions**.
- **Draft, report, and PDF:** paragraphs that cite an answer start with its mark, and the
  report's **Follow-up questions** section lists each question with its sources, answers, and
  the sections that cite them, or says it is still open.
- **Verify** lists a question with no approved answer, or whose answers the report no longer
  cites, as a limitation.

## Read and save the report

Finished runs open the **Report** tab. **Read report** returns to it from any stage. **Show
Markdown source** shows the saved text and **Show rendered view** returns.

Select a citation such as **E1** to open the source inspector: the evidence title, the exact
quote, the source title and link, its ID, the retrieval date, and the saved segment. PDF
citations include the page. **Inspect saved passage** opens the source text at that segment,
and **Back to reading** closes the inspector. The source cards under **Trace claims to sources**
group cited evidence by source; a source that wasn't read never counts as support.

The rendered report uses everyday words for the engine's notes. For example, "82 segments
omitted by lexical context selection" reads as "82 passages were left out to stay within the
model's length limit". Only the display changes; `report.md` and downloads keep the saved
wording.

Once Verify is approved, **Save as PDF** opens the browser's print window with just the report,
in dark ink on white, and a short note on how it was checked. Links to files on this computer
are left out because a PDF can't open them. In Safari, use the **PDF** menu in the print window.
In the iPhone app, **Save as PDF** opens the share sheet instead.

Some older reports have extra reading versions; see [Older runs](#older-runs).

## Usage and cost

**Review activity** lists every approval with its generation and round. In a live run, each step
also shows what it used: model calls (with retries), tokens and their cost, searches, and
downloads. **Used so far** adds them up. The cost is what Hugging Face reports with each reply.
SerpApi bills by plan, so searches show no price unless you add `SERPAPI_COST_PER_SEARCH`
(dollars per search, for example `0.015`) to `.env` and restart the dashboard.

Model calls and output tokens are separate limits. A reply can be cut off at its token limit
while calls are left over. The dashboard spots this in the saved reply and suggests **Adjust
limits & rerun**; a plain retry could reuse the same cut-off reply from the cache. When both
replies were complete but the stage's checks rejected them, it says so instead, with each
attempt's reason. A Draft that must cite a pick or answer a follow-up question needs usable
evidence for it, so fix that at Evidence and retry.

## Clean up your history

**Clean up history**, at the foot of the sidebar, lists every run with a checkbox. Pick runs one
by one, or use **Finished demos & replays**, **All finished**, or **None**, then choose
**Remove**. **Run details** on a run's page has the same option as **Remove from history…**.

Removing moves the whole run folder to `runs/.trash/`, which Git also ignores. A removed run
leaves the sidebar, the command line, and replay, but nothing in it changes, and **Restore** puts
it back. **Delete removed runs permanently…** asks once more, then erases them; that can't be
undone.

The dialog keeps back, with the reason shown, a run that has a task running or queued, a run a
terminal command is using, and a run an unfinished replay still reads. A guarded copy or upgrade
copies what it needs when it is made, so removing its source run doesn't affect it.

## After a restart

Runs, approvals, and checkpoints are saved on disk; jobs are not. A restart doesn't resume
unfinished work or spend requests on its own. Reload the page, select the run, then approve its
pending review or retry the interrupted stage. A request that was in flight may already have
been charged. Check the run list before starting the same question again.

## Older runs

Runs keep the runtime they were made with, so saved runs behave as they did. The dashboard says
when a run uses an older runtime.

| Runs made before | What's different |
| --- | --- |
| Schema 2 | No reserve sources or coverage check. **Create guarded copy** starts a new run with the approved Scope and saved responses |
| Schema 3 | The model wrote the report as free Markdown. **Create automated copy** starts a new run with structured reports; Evidence and Draft may need new, paid model replies |
| Schema 4 | Thin pages are only flagged, under 1,500 characters, and still count as sources |
| Schema 5 | Read stops once coverage is met, so **Use this source** and **Move to reserves** only change the order |
| Schema 6 | No follow-up questions panel |
| Schema 7 | One reply budget for every stage; reruns don't offer **Output token ceiling** |
| Schema 8 | No check that saved text matches its title, and picks can't be set aside |
| Schema 9 | No evidence titles; cards and reports show the ID alone |

A few early reports have extra reading versions, shown only while their hashes still match the
original. One is a **reading copy** that only repairs missing line breaks; the toolbar then
offers **Download reading copy** next to **Download Markdown**. Another is an
[editorial revision](report-quality.md#editorial-revisions-of-older-reports), selected by
default, with **View original report** to return to the pipeline's own report.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| **Start research** is disabled | Start the server with `--env-file .env`; both keys must be set. Demos still work |
| Session error after restarting the server | Reload the page; the session changes on every start |
| Handoff changed while you were editing | Reload that file, redo the edit, then save |
| Model request cap used up | Check the count, then **Rerun** with a higher model request cap |
| Reply cut off at its token limit | **Adjust limits & rerun** with the suggested larger allowance. More model calls can't lengthen a reply |
| Access denied (403) | The site refused automated downloads. Read tries reserves; you can add your own copy of the document |
| Downloaded · N/M segments selected | The text was read; some segments were left out of the model's context. Open the text to see which, and add any that matter |
| Coverage needs a decision | See [When Read finds too few sources](#when-read-finds-too-few-sources) |
| Search limit note | Some planned searches were skipped. Rerun Discover with a higher cap if needed; later stages will be cleared |
| Pausing takes a while | The current request finishes first; the run stops before the next approval |
| Run is busy | Wait for its dashboard task or terminal command to finish |
| A file won't open | Binary, large, and private files aren't served. Open the run folder directly |
| Markdown looks plain | The viewer supports basic headings, lists, quotes, code, tables, and links |
