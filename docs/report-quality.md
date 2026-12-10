# Report argument and source traceability

A useful research report needs both an argument and an inspectable evidence trail. A
working link or matching quotation alone does not establish that an interpretation is
justified. The report should state a qualified answer, develop supporting points in
paragraphs, explain limits, and conclude without introducing new facts.

## Reading the report

The dashboard's report outline identifies the main claim, supporting analysis/findings,
conclusion, and references. These are heading-presence checks, not automated judgments
of argument quality. Citation counts distinguish cited sources from evidence records:
several records can come from one source and do not constitute independent corroboration.

Select an evidence citation such as **E1** in the prose or in **Trace claims to sources**.
The inspector shows the approved claim, exact excerpt, interpretation caveat, source title
and original URL, source ID, recorded retrieval time, and normalized segment location.
For PDFs it also identifies the extracted page. Publication dates are not inferred from
retrieval dates or URL paths. Source content hashes are available under provenance details.

**Inspect saved passage** opens the normalized source text at its segment marker.
**Inspect evidence record** opens the generated evidence table. **Back to reading** closes
the inspector without leaving the argument. A webpage's `p1-b2` marker identifies a
normalized chunk, not the original site's second paragraph. Only PDF page numbers are
presented as original document page locations.

The server checks the citation/evidence/source IDs and exact excerpts, compares selected
segments with the full saved source text, and checks that text against its Read approval
hash. Unknown evidence IDs, altered quotes, or changed source files appear as provenance
issues. Unread sources are excluded from the cited-source cards.

## Editorial revisions of older reports

Before schema 3, the model wrote reports as free-form Markdown. One such live report was later
revised outside the pipeline as `report.reviewed.md`, using only its approved evidence records,
to add an explicit main claim, supporting paragraphs, conclusion, bibliography, and an
evidence-to-source table.

The dashboard labels a revision like this as an **editorial revision**. It has not received a new model
review; the saved model audit applies to the original draft. **View original report**
preserves access to the pipeline output, audit, and earlier wording. Downloading Markdown
exports the version currently selected in the reader. Standard relative links in the
revision work when it remains alongside the run's evidence and source files.

`factory/report-revision.json` binds the revision to the original report, evidence JSON,
selected documents, source catalog, audit, and each full normalized source file. The server
requires all hashes and mechanical citation checks to match before making the revision the
default reading view. A changed input, damaged revision, missing structural section, or
unknown citation causes a fallback to the original report. No model or search request is
made while displaying or checking the report. The original pipeline report remains the
target of deterministic saved-response replay; the editorial revision is a separate artifact.

## Default for every new run

New CLI and dashboard runs use schema 9 and `report_format: structured-v1`, including both
offline fixtures and topic-independent live runs. No editorial sidecar or manual Markdown
repair is required for the default report structure and source trail.

1. **Evidence:** Python creates saved passages with stable IDs, source/segment identifiers,
   and exact offsets. The model sees them grouped under each source's title and host, and selects passage IDs and interprets them. Python supplies
   the quotation, IDs, and ledger entry, avoiding retyped, stitched, or paraphrased quotes.
2. **Follow-up:** previously approved records are loaded from their integrity-checked review
   snapshot and retained unchanged. New records receive new IDs. Remaining search suggestions
   become open gaps once the one semantic follow-up allowance is used. Each search that runs
   becomes a follow-up question (F1, F2…), and each new record lists in `answers` the
   questions it helps answer. Python rejects unknown IDs.
3. **Draft:** the model returns separate fields for the main claim, supporting paragraphs,
   conclusion, disagreements, and limitations. Each claim/paragraph/conclusion identifies
   approved evidence IDs. Python writes consistent Markdown sections and individual citations.
4. **Source trail:** Python generates References and Evidence trail from saved source metadata
   and approved evidence, including exact quotations, original URLs, retrieval times, and
   PDF pages or clearly labeled normalized segments. Only cited sources enter References.
   After a follow-up search, a **Follow-up questions** section comes first. Each question has
   a symbol (◆ F1, ▲ F2…) and a line naming the sources found for it and read, the evidence
   that answers it, and the report sections citing that evidence. A question with no approved
   answer is listed as still open, and one whose answers are not cited says so. References
   say **Found for follow-up ◆ F1**, and the evidence trail says **Answers follow-up ◆ F1**.
   The Draft must cite at least one answer for each answered question.
   Wherever these sections name an evidence record they give its title too: the evidence trail
   heads each record **E3 — Street trees cut nearby summer air temperatures by about 2°C**,
   and a follow-up line reads "Answered by E3 — …; E5 — …. Cited in …". The title is a short
   plain-English summary of what the quote shows, approved at Evidence review, and the trail
   says it is not a quotation. The quote below it is the evidence. A record from a run made
   before schema 9 has no title and is named by its ID alone.
5. **Review/export:** required section order, paragraph citations, known IDs, and exact excerpts
   are checked again. The authoritative narrative remains editable in `05_draft/draft.md`.
   Export writes `report.md` and `traceability.json`, including each cited paragraph's evidence
   IDs and their source records, each claim's section and follow-up questions, and the trail
   for each follow-up question. The dashboard opens the rendered report and citation inspector.

`composition.json` saves the original structured model output. Human edits belong in the
narrative of `draft.md`, above `<!-- report-provenance:start -->`. The region from that marker
through `<!-- report-provenance:end -->` is regenerated on approval/export; metadata fixes
belong in the reviewed upstream source catalog, not in invented reference entries. Standard
relative file links work in any Markdown viewer. The dashboard additionally navigates to normalized
source segment markers; HTML segment IDs do not claim original webpage paragraph numbers.

Unknown passage or evidence IDs receive at most one feedback retry, counted against the
same model-request cap. Invalid output after two attempts stops with a diagnostic. There
are still four model requests in the normal, single-pass six-stage workflow. With no approved
evidence, code emits an explicit unanswered report with no fabricated citations; this is
workflow completion, not successful research.

Schema 4 changes how sources and text are chosen, not the report format. Schema 5 makes
Evidence quote, and the Draft cite, each source the reviewer picked at Discover. Schema 6
traces follow-up questions from their sources to the report. Schema 8 excuses a pick whose saved
text doesn't match its own title, lets Evidence release a pick with nothing usable, with a
reason, and keeps a "nothing relevant found" claim out of the evidence. Schema 9 gives each
evidence record a plain-English title shown beside its ID. See the
[roadmap](roadmap.md). Existing runs and replays retain their original trusted runtime and
frozen prompts. A
version-2 run shows **Create automated copy**, which inherits its approved Scope and matching
saved responses while using the new defaults. Its original report and approvals stay intact.
New schema prompts generally need new Evidence/Draft responses in live mode; a live copy
may therefore incur charges. Explicit reruns of an old run retain its original generator.

Run a no-key example:

```sh
uv run --no-editable research demo --topic architecture --auto-approve
uv run --no-editable research demo --topic urban-trees --auto-approve
uv run --no-editable research replay RUN_ID
```

Open `runs/RUN_ID/report.md` in the dashboard and inspect `traceability.json`. The tests cover
both topics, malformed IDs, retries, citation and structure damage, follow-up retention, edited
narrative, old-runtime compatibility, and deterministic replay.

These mechanisms automate structure and provenance, not judgment. A real source passage
can still be misinterpreted, irrelevant, biased, or insufficient to establish the main claim.
Semantic review and the default human review gates remain necessary.

## Learning exercise

Open the [architecture example report](../examples/architecture/report.md). Read the main
claim and explain which evidence IDs support it. Choose one supporting paragraph and identify
its point, supporting excerpt, interpretation, and limitation. Follow one citation to its saved
segment. Finally, check that the conclusion synthesizes the body rather than adding a new fact.
To practice with PDF page labels, work through
[milestone 3](learning-guide.md#milestone-3--follow-a-document-into-evidence) first.

Ask: How many independent sources support each point? Does a source report its own work,
summarize someone else's, or describe research still in progress? What does the exact quotation
leave uncertain? Can someone reach the source passage without trusting the model's summary?
