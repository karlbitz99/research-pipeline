# Discover — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Source selection standards |
| working | 01_scope/plan.json | Initial queries |
| working | brief.json | Explicit local inputs |

## Process

Deterministic Python calls SerpApi, preserves result order, removes duplicate canonical URLs,
and places local inputs before web candidates. A follow-up pass uses the approved evidence
stage's proposed queries and retains the previous approved inventory. Enforce run limits.
Snippet text is discovery metadata, not evidence. No model call occurs in this stage.

## Outputs

`02_discover/sources.json` is authoritative. Remove or reorder sources here before approval.
Local sources must be existing explicit inputs; source IDs remain stable.

## Verify

Review relevance and diversity. SerpApi rank is not a quality score. Confirm selected URLs.
