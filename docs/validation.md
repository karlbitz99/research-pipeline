# Validation record

Revalidated locally on 30 November 2026 using Python 3.11.8 and the included uv lockfile.
The original implementation checks were performed on 23 November; the table below records
the submission preparation checks and retained document-ingestion evidence.

| Check | Result |
| --- | --- |
| Automated tests | 45 passed |
| Ruff | Passed |
| Separate-process resume with edited handoff | Passed |
| Clean copied checkout, locked installation, both published replays | Passed; locked packages downloaded where the cache was missing |
| Attached 21-page ICM PDF ingestion | Passed; full normalized text retained, context selection omissions recorded |
| Architecture and urban-tree fixture workflows | Both completed; architecture walkthrough resumed through six gates with edits at Scope and Evidence |
| Strict replay for both final examples | Byte-identical reports, zero external requests |
| Local documentation links | Checked; no missing targets |
| Real Hugging Face / SerpApi calls | Not performed; live integrations remain unverified |

The tests cover review edits, reruns, invalidation, bounded follow-up, replay integrity,
missing cache entries, exhausted budgets, malformed JSON, mocked service contracts,
live-mode wiring with mocked boundaries, failed-stage recovery, source parsing failures,
public-address/redirect checks, path containment, and citation/excerpt checks. An optional
SOCKS-support warning is emitted by a third-party import in this environment; it does not
affect these no-network tests. Model quality and scientific validity were not evaluated.

## Submitted examples

- [Architecture walkthrough](../examples/architecture/report.md), completed on 30 November
  from the saved 25 November run. Both scope and evidence edits are captured in review hashes.
- [Urban-tree fixture](../examples/urban-trees/report.md), completed on 30 November using
  fictional observations to demonstrate interpretation labels and uncertainty.
- [Machine-readable validation evidence](validation-evidence.json).

The walkthrough and approvals were performed by assistant automation; independent user
rehearsal and assessment of real research quality are not established by these checks.
The earlier 23 November local run also parsed the user-supplied PDF. That uploaded PDF
is not included in the published examples, which contain only authored fixture material.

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
