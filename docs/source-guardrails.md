# Source acquisition guardrails

A search result is a candidate, not a usable source. In the original pilot run,
two selected pages returned HTTP 403 and only one supplied readable text. The old cap of
three selected sources left no room to replace them. The new pipeline keeps reserves,
separates source counts from request counts, and checks coverage before Evidence.

These are project additions to the ICM/LangGraph hybrid. ICM makes the policy, catalog,
and coverage decision inspectable file handoffs. LangGraph routes a bounded recovery
branch and pauses at the separate review node. Neither framework guarantees source quality.

## Defaults and stopping rules

| Setting | New live default | Meaning |
| --- | --- | --- |
| Usable source target | 3 | Documents with enough full-sentence text, excluding exact duplicate normalized text |
| Minimum full-sentence text | 1,200 characters | Below this a web page is "thin": kept for Evidence, not counted. CLI `--min-source-prose`; 0 turns it off |
| Match with title and preview | A third of 6+ words | Saved text holding fewer of the title's and search preview's distinctive words is "off topic": kept for Evidence, not counted |
| Candidate pool cap | 10 | Selected and reserve candidates retained after URL deduplication |
| Distinct processed source cap | 8 | Different sources attempted; failed sources still count |
| Download attempt cap | 8 | Actual fetch requests, including retries; cache hits cost no new request |
| Search request cap | 5 | SerpApi attempts shared across initial discovery and later rounds |
| Model request cap | Dashboard 8; CLI 16 | Includes retries; unchanged source parsing uses no inference |
| Output tokens per model response | 4,000 | Reply length, separate from model-call count |
| Recovery rounds | 1 acquisition; 1 semantic | Read recovery and Evidence follow-up share the request budgets |

Review all values before starting. Live request caps are not dollar budgets. A logical
download can follow at most six validated redirects; the download counter is not a count
of individual TCP connections. Per-URL requests have at most one automatic retry. Download
size remains 10 MB and each network request has the existing timeout/public-address checks.

Offline demos target at most two authored fixture sources. They label origin diversity
and research quality as unevaluated. The low-level `Settings` and offline fixtures retain
their 2,000-output-token default; the live CLI/dashboard select 4,000 explicitly.

## What happens at Discover and Read

1. Discover collects results from permitted planned queries, preserving query provenance.
   Search snippets stay discovery metadata. URL deduplication removes repeated candidates.
2. Explicit local inputs take priority. A visible heuristic ranks web results using lexical
   relevance, a small education/government-domain preference, and host diversity. Search
   order breaks ties. Likely copies of one work are fallbacks behind their original. Review the
   candidates yourself: these signals do not establish quality. In a follow-up, new finds are
   ranked by the query that found them and come before old reserves.
3. Read tries every selected source, then reserves in order until the coverage baseline is met
   or a source/download cap is reached. At the Discover gate the dashboard's **Use this
   source** adds a reserve to the selected list as a reviewer pick (`reviewer_pick`), and
   **Move to reserves** takes one off. Evidence must quote each pick that has usable text, with
   one more passage allowed for each, and the Draft must cite it. A pick that can't be read is
   named in the coverage issues instead of being replaced. So is a pick whose saved text is off
   topic (step 4); Evidence need not quote that one. If Evidence finds nothing relevant in a
   pick, the model lists it in `unusable_picks` with a reason instead of quoting a non-answer,
   and Python records it in `evidence.json` as a `released_picks` entry. Approving the Evidence
   review accepts the release, the Draft need not cite that pick, and the reason reaches the
   report's limitations. A reviewer can release a pick the same way, and approval refuses a
   pick with neither a quote nor a release, and any claim that a passage has nothing relevant. Runs made before schema 5 stop once
   coverage is met, so a selected source late in their list can stay unread. Read records
   failures and replacement history instead of dropping failed sources from the catalog.
4. Read retains full normalized text with page/paragraph markers. BM25 word ranking chooses
   segments under one budget shared by all sources and records omissions. The dashboard marks
   each segment as sent or left out, and lets you add one at the Read gate. Exact normalized
   text hashes prevent duplicate documents from inflating the usable count. A search result's
   title and preview describe the page the search engine saw, so Read checks that the saved text
   contains at least a third of their distinctive words (four letters or more, common endings
   folded, words of the host name left out). With six or more words to go on, text below that is
   `off_topic`: usually the site's home page, a login wall, or a page that only links to the real
   document. Local documents, fixtures, and scripts written without spaces are not judged. Read
   does not follow links out of a saved page: a link chosen from an untrusted page would let that
   page steer downloads and spend the fetch budget, and the page in the run that prompted this
   check held no link to the document anyway. Supply the real document as a local input instead.
5. `03_read/coverage.json` records counts, distinct origins, issues, and the current decision.
   Review recomputes its assessment and signature from actual source text; an old decision
   cannot silently approve edited content.

| Display/status | Meaning and response |
| --- | --- |
| Selected candidate | Discovered URL; no evidence text yet |
| Downloaded | Readable normalized text exists |
| Downloaded · N/M segments selected (`partial`) | Extraction succeeded; some text was omitted from bounded model context |
| Very little text · not counted (`quality: thin`) | Too few full sentences to count; often a cookie banner, login page, or catalogue entry |
| Doesn’t match its title · not counted (`quality: off_topic`) | The saved text shares too few words with the title and search preview; often the site's home page or a page linking to a PDF. Add the real document with **Add PDF or Markdown** |
| Access denied (403) | The site refused automated access; try reserves or supply an accessible local document |
| Temporarily unavailable | Retryable network/server error remained after the bounded policy |
| Unsupported | No supported readable text, such as an empty/scanned PDF requiring OCR |
| Duplicate content | Exact normalized text matches another source; excluded from coverage |

HTTP 401/403 and other terminal failures do not get automatic retries or access bypasses.
They are cached within the run, and matching inherited responses can also be reused in a
guarded copy. HTTP 408/429/500/502/503/504 and transient connection failures may receive one
retry. A numeric or HTTP-date `Retry-After` is honored only within the configured wait
budget (at most 30 seconds); a longer wait leaves a temporary failure for review. Replay
never waits for a provider or contacts a network service.

## The coverage decision

For a target of at least two, live runs require at least two distinct host/local origins
as a baseline. Origins are not independent publishers: mirrors, subdomains, related
organizations, or copied claims can still mislead. Counts do not prove topical coverage,
truth, or semantic support. Inspect excerpts and subquestions at Evidence review.

Even automatic mode pauses when Read is below its baseline:

- **Find replacement sources:** approve a single acquisition recovery round if searches,
  download attempts, and source capacity remain. Existing readable text is retained.
- **Add PDF or Markdown:** create a new guarded copy with an explicit snapshotted document.
  It inherits the unchanged approved Scope and matching saved responses, then pauses at
  Discover. The original run is preserved. Uploads must be nonempty and at most 10 MB.
- **Continue with limited coverage:** requires at least one readable document, which may be
  thin, and a written reason. The reviewed decision, failures, and coverage limitations reach the audit/report.

No readable text at all always blocks Evidence. This prevents paying for synthesis without any
source material. Changing text or the source catalog invalidates the old coverage signature
and requires another decision. Explicit local inputs are research data and cannot grant
tool permissions. Live Evidence sends selected source text to the configured inference
service only when Read is approved.

## CLI walkthrough

Run commands from the repository root after locked installation. Replace `RUN_ID` with
the printed identifier. The first command is live and can consume service credits:

```sh
uv run --env-file .env --no-editable research run "Your research question" --mode live --target-sources 3 --max-sources 8 --max-fetch-calls 8 --candidate-pool 10 --max-search-calls 5
uv run --no-editable research status RUN_ID
# Approve Scope, then Discover. Live execution requires the saved environment.
uv run --env-file .env --no-editable research review RUN_ID --approve
```

At sparse Read, select exactly one appropriate option:

```sh
uv run --env-file .env --no-editable research review RUN_ID --approve --find-more
uv run --env-file .env --no-editable research review RUN_ID --approve --accept-limited "Why this narrower coverage is acceptable"
uv run --env-file .env --no-editable research upgrade RUN_ID --input /absolute/path/source.pdf
```

`upgrade` creates a separate run; it does not replace the original. It requires an approved,
unchanged Scope and cannot derive from a replay. A CLI upgrade starts Discover, which may
make uncached search calls. Inspect its printed run ID. A stage rerun keeps cumulative
request counts and archives dependent outputs and previous settings:

```sh
uv run --env-file .env --no-editable research rerun RUN_ID --from read --max-fetch-calls 10 --max-sources 10
uv run --no-editable research replay COMPLETED_RUN_ID
```

## Earlier runs and reproducibility

The version-1, version-2, and version-3 runtimes and stage instructions are bundled as trusted
compatibility assets. Each source hash is verified before use. Known old runs retain their original
checkpoint behavior, contracts, and report replay. Unknown implementation hashes stop
with a version error; a manifest cannot name arbitrary executable code.

The dashboard labels these old runs and offers **Create guarded copy**. CLI users can
use `research upgrade RUN_ID`. The copy validates the approved Scope, snapshots explicit
inputs, and imports integrity-checked recordings. It records `derived_from` and inherited
Scope approval. Imported request counts are rebased to zero for this new run while original
counts remain provenance. Cache reuse is visible; a new input with no matching saved response
is still a strict replay cache miss. Older reports are not relabeled as guarded research.

Request limits are cumulative across reruns of the same run. Creating a copy explicitly
starts a new budget and does not erase the original run's usage. Live procedures remain
repeatable, not deterministically identical; deterministic replay requires the saved
responses, frozen instructions, reviews, and compatible implementation.

## Learning exercise and validation

Start a guided architecture demo in the dashboard. At Discover, edit `sources.json` to
retain just one source and no reserves, then save and approve it. Read should show one
usable source against a target of two and stop before Evidence. Try submitting limited
coverage without a reason; it must be rejected. Add a short synthetic Markdown document
and inspect the new run's inherited Scope, input snapshot, and readable text. Compare the
original run to confirm that its brief and source inventory were preserved.

Explain back: Why can three selected pages yield only one usable source? Why does a retry
consume a download attempt but a cache hit does not? What does the origin check leave
uncertain? Why do source recovery and semantic follow-up have separate round counters?
Which files would let a reviewer reconstruct a limited-coverage decision?

Relevant code: `acquisition.py` defines ranking/classification/coverage; `sources.py` enforces
public fetching; `adapters.py` records requests and bounds retries; `engine.py` handles
replacement, review, recovery, derivation, and replay. `compat.py` pins legacy behavior.
Dashboard actions use the same runtime and validators as the CLI.

The [validation record](source-guardrails-validation.json) records 110 passing tests and
browser checks without new live research calls. Guarded live runs have since gone from
download to report; see the [current validation record](validation.md). OCR, browser rendering, authenticated sites, and access-control
bypass remain outside this version.
