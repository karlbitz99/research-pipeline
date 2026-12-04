# Discover — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Source selection standards |
| working | 01_scope/plan.json | Initial queries |
| working | brief.json | Explicit local inputs |

## Process

Deterministic Python calls SerpApi for the planned queries, removes duplicate canonical URLs,
and collects a bounded candidate pool across all queries before selection. Local inputs
come first. A visible relevance/domain heuristic ranks web candidates, with different
hosts preferred before repeated hosts; this is not proof of quality or independence.
Retain reserve candidates and their query provenance. A likely copy of one work on another
site is marked and kept as the fallback behind its original. A follow-up or recovery pass
retains the approved Read inventory, including unavailable sources and replacement history.
It ranks new finds by the query that found them, ahead of the reserves in reviewed order, and
puts sites that already refused access last. When Evidence sent the relay back with follow-up
searches, Python numbers each as a follow-up question (F1, F2…) in `follow_ups`. A source is
found for a follow-up when that question is among its `discovery_queries`.
Snippet text is discovery metadata, not evidence. No model call occurs in this stage.

## Outputs

`02_discover/sources.json` is authoritative. `sources` are selected entries; `candidates`
are reserve entries. Remove or reorder either list before approval; removed selected
entries are not silently reintroduced from reserves. Read tries every selected entry. To add
a reserve as a reviewer pick, move it into `sources` with `reviewer_pick` set to true:
Evidence must then quote it and the Draft must cite it.
Local sources must be existing explicit inputs; source IDs remain stable. Keep `follow_ups`
as Python numbered them: Evidence, Draft, and the report trace each follow-up question by its ID.

## Verify

Review relevance and diversity. SerpApi rank is not a quality score. Confirm selected URLs.
