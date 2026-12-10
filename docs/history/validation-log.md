# Validation log

> The dated record of checks from 23 November to 2 December 2026, kept as written. Test counts
> and words such as "current", "not yet generated" or "unverified" describe the day each entry
> was written. For the current state, see the [validation record](../validation.md).

## Checks on 2 December 2026 (schema 4)

These checks were run on the schema-4 runtime with Python 3.11.8 and the locked packages. For
current test counts, see [Project status](../../README.md#project-status).

| Check | Result |
| --- | --- |
| Python tests | 172 passed |
| Dashboard progress tests (Node) | 25 passed |
| Ruff | Passed |
| Submission check | Passed: both demos completed and replayed byte for byte, with no external requests |
| Published examples | Refreshed with schema 4; both replayed byte for byte, with no external requests |
| Older runs | 13 finished runs from schemas 1 to 4, five of them live, replayed offline with identical reports |
| Clean rebuild of the Python environment | All 70 package versions matched the previous environment |
| Live runs | Five finished, two of them on schema 4 |
| Dashboard in a browser | Demo approvals on desktop, the phone layout, and keyboard focus on a run page |

Both finished schema 4 live runs stayed within their limits, included one evidence follow-up,
and ended with no mechanical citation errors:

| Run | Model requests (max 8) | Searches (max 5) | Downloads (max 8) | Approvals | Approvals with edits |
| --- | --- | --- | --- | --- | --- |
| First | 5 | 5 | 5 | 9 | 8 |
| Second | 5 | 5 | 8 | 9 | 0 |

**What this does not show:**

- **Research quality.** It has not been measured. No errors in the mechanical checks means the
  quotes exist in the sources, not that the claims follow from them.
- **The second run's accuracy.** It was approved without edits, and nobody has independently
  checked its report. The first run's problems are in the [core fixes plan](core-fixes-plan.md).
- **Some dashboard states in real use.** The backward baton trip, a failed stage, reduced
  motion, and live timing were checked with altered page data or a forced setting. Screen
  readers were not tested.

The submission check record is `.checks/submission.json`, which Git ignores. Run the commands
under [Published examples](#published-examples) to repeat these checks. The submission check
adds demo and replay runs to your `runs/` folder.

### Refreshed saved walkthroughs

On 2 December, the schema-1 published examples were replaced with new schema-4,
`structured-v1` fixture runs:

| Example | Run ID | Review gates | Edited gates |
| --- | --- | --- | --- |
| Architecture | `2026-12-02-a927bd78ea` | 6 | Scope and Evidence |
| Urban trees | `2026-12-02-991368af17` | 6 | None; automatic approval |

Both now include structured reports, references, evidence trails, Read coverage,
passage selections, structured draft composition, and `traceability.json`. The architecture
edit keeps the original quote and identifiers while attributing E1 to its teaching note;
the approved wording reaches the report. Tests, lint, and replay passed before publication.
The published copies were then replayed separately to verify the exported artifacts.
See the [machine-readable refresh record](walkthrough-refresh-validation.json).

All generation, edits, and approvals were scripted, using synthetic fixtures, with zero
external requests. The recorded semantic review explicitly
states that no model evaluated support. These runs demonstrate current workflow mechanics,
not independent human rehearsal, fresh research, or research quality. Dated descriptions
below refer to the original publication, not these refreshed files.

## Earlier checks

Everything below is the original dated record, kept as written. Test counts and statements
such as "not yet generated" or "unverified" describe the version and date they were written
for.

Revalidated locally on 1 December 2026 using Python 3.11.8 and the included uv lockfile.
The original implementation checks were performed on 23 November; the table below records
the release preparation checks and retained document-ingestion evidence.

| Check | Result |
| --- | --- |
| Automated tests | 132 passed, including acquisition, dashboard, compatibility, and private setup checks |
| Ruff | Passed |
| Separate-process resume with edited handoff | Passed |
| Clean copied checkout, locked installation, both published replays | Passed; locked packages downloaded where the cache was missing |
| Attached 21-page ICM PDF ingestion | Passed; full normalized text retained, context selection omissions recorded |
| Architecture and urban-tree fixture workflows | Both completed; architecture walkthrough resumed through six gates with edits at Scope and Evidence |
| Strict replay for both final examples | Byte-identical reports, zero external requests |
| Local documentation links | Checked; no missing targets |
| Hugging Face live access | Token authentication/permissions and a schema-valid live Scope response passed after credits were added |
| SerpApi live access | Account authentication and one independent search passed; 10 organic results returned |
| End-to-end live report | Not yet generated; original smoke run at Scope review, pilot run at Evidence review |
| Source acquisition guardrails | Passed mocked failures, bounded replacement/retry, sparse/zero-source review, duplicate/origin checks, saved replay, legacy resume/copy, and upload validation |
| Guardrail browser flow | Passed sparse Read stop, required reason, explicit limited continuation, Read rerun history, local Markdown upload into a derived copy, and 390px layout |
| Local dashboard | Browser-tested guided edit/resume across a server restart, six approvals, report-to-evidence-to-source links, replay, automatic urban-tree demo, architecture guide, and 390px layout |

The tests cover review edits, reruns, invalidation, bounded follow-up, replay integrity,
missing cache entries, exhausted budgets, malformed JSON, mocked service contracts,
live-mode wiring with mocked boundaries, failed-stage recovery, source parsing failures,
public-address/redirect checks, path containment, and citation/excerpt checks. An optional
SOCKS-support warning is emitted by a third-party import in this environment; it does not
affect these no-network tests. A live planning error was identified and corrected at the
Scope gate: ICM was mischaracterized as policy enforcement, and source domains were
unverified. This is not a controlled evaluation of model quality or scientific validity.

## Published examples

Historical publication details follow. The linked example paths now contain the schema-4
refresh described above; the November dates describe their previous versions.

- [Architecture walkthrough](../../examples/architecture/report.md), completed on 30 November
  from the saved 25 November run. Both scope and evidence edits are captured in review hashes.
- [Urban-tree fixture](../../examples/urban-trees/report.md), completed on 30 November using
  fictional observations to demonstrate interpretation labels and uncertainty.
- [Machine-readable validation evidence](validation-evidence.json).

The walkthrough and approvals were performed by assistant automation; independent user
rehearsal and assessment of real research quality are not established by these checks.
The earlier 23 November local run also parsed the user-supplied PDF. That uploaded PDF
is not included in the published examples, which contain only authored fixture material.

Dashboard browser checks created new local demo runs and a saved replay with zero external
requests. Opening the existing live run did not advance it: its Scope plan and manifest
hashes remained unchanged. The dashboard reuses the tested CLI/runtime live adapters, but
a full live end-to-end dashboard run has not been performed. See [dashboard instructions](../dashboard.md)
and the [dashboard validation record](dashboard-validation.json).

The subsequent pilot live run reached Evidence. Two original 2,000-token responses
were cut off mid-JSON despite only 3/8 model calls being used. After the dashboard fix, a
4,000-token stage rerun produced valid JSON on its second attempt (5/8 total calls). Exact
excerpt checks then found two quote/location mismatches, and assistant review removed two
incomplete or unsupported items. Four corrected records pass mechanical validation; human
Evidence approval and a complete live report remain pending. Search/fetch counts stayed
2/3 during recovery. See the [investigation](evidence-debug.md) and
[current check record](evidence-debug-validation.json). These results do not establish
model-only semantic quality or independent human evaluation.

Private `runs/` directories remain ignored by Git. The shareable `examples/` directories
contain only synthetic data, saved responses, frozen instructions, and review snapshots.
To rerun checks or generate fresh local demos:

```sh
uv sync --locked --no-editable
uv run --no-editable research demo --auto-approve
uv run --no-editable research demo --topic urban-trees --auto-approve
uv run --no-editable pytest
uv run --no-editable ruff check .
uv run --no-editable python scripts/check_submission.py
```

The first installation needs access to PyPI unless the required distributions are already
cached. Offline **pipeline execution** does not mean dependencies install without downloads.

The source-guardrail change was validated on 1 December with 110 passing tests, Ruff,
JavaScript syntax checking, and offline dashboard interaction. A guarded pilot copy
was prepared at Discover from approved Scope and three saved searches: three selected
sources, seven reserves, and zero new external requests. The original run was unchanged.
The new guardrails have not been validated through a fresh live download-to-report run.
See [guardrail behavior and exercises](../source-guardrails.md) and the
[machine-readable check record](source-guardrails-validation.json). Historical validation
records describe their original runtime versions and have not been rewritten.

A subsequent guarded pilot run reached three readable sources and exposed two
invalid Evidence quotations. The dashboard now preflights citation checks, reports exact
per-item problems, and reopens saved failed Evidence reviews without regeneration. The
run was corrected to five mechanically valid records and left for user review, with usage
unchanged. All 115 tests pass. See the [quotation investigation](evidence-review.md) and
[check record](evidence-review-validation.json). This is distinct from the earlier output
truncation and source-acquisition failures; a complete live report remains pending.

The next user-driven follow-up produced four rewritten quotations and replaced the active
Evidence without receiving the prior approval as prompt context. Dashboard comparison and
explicit restoration now recover reviewed records against the current source text. Six
assistant-reviewed records pass citation validation, including one from the newly read
Brookings PDF. Usage, source text, provider recordings, and earlier approvals were unchanged
during recovery. All 119 tests pass, including an actual offline follow-up, restoration,
and exact replay. See [the follow-up diagnosis](followup-evidence.md) and
[check record](followup-evidence-validation.json). The core still generates a complete
candidate set on follow-up; this change exposes drift and provides explicit recovery.

The user subsequently completed all six gates of the guarded pilot live run and a
report was generated. The saved run records four model requests, two searches, and three
download attempts. Its warnings and limitations remain available; workflow completion does
not establish independent semantic or historical validity. Report viewing now defaults to
rendered Markdown and automatically opens on completion. Browser checks cover the live
report, source toggling, citation navigation, and an offline completion transition. A
whitespace-only reading copy repairs the collapsed line breaks in this particular model
draft without modifying the report, manifest, or replay records. All 123 tests pass; see
[the rendering validation record](report-rendering-validation.json).

Report argument and source-traceability changes were checked with 132 passing tests. The
current editorial revision has all four required structural sections, six cited evidence
records, and four sources. Citation inspection was browser-tested through a saved webpage
segment and a PDF page, including original/revised/source views and desktop/narrow layouts.
The revision is separate from the original pipeline report and has not received a new model
review. Its provenance hashes are checked before display. See [report quality](../report-quality.md)
and [the traceability check record](report-traceability-validation.json).

Schema-3 automatic reports pass all **146 tests** and lint. The submission check built both
fixture topics with no manual edits and reproduced their reports byte for byte, with zero
external requests. It also generated replay-identical paragraph/evidence/source mappings
in `traceability.json`. Bounded invalid-reference retries, citation and structural damage,
reviewed prose preservation, generated bibliography repair, follow-up ledger retention,
and schema-2 runtime compatibility are covered. The completed pilot live run was
replayed separately with its original runtime: its report was identical and original hashes
and usage stayed unchanged. Browser checks verified a new rendered report, section navigation,
exact-excerpt inspection, and saved-source navigation. The new live schemas remain unverified
by a paid smoke run. See [the machine-readable record](automatic-reports-validation.json).
