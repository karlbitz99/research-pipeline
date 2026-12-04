# Evidence — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Citation and inference rules |
| working | 01_scope/plan.json | Research subquestions |
| working | 04_evidence/passages.json | Saved passages grouped by source, with stable passage IDs |
| working | 04_evidence/previous_evidence.json | Previously approved records retained by Python |
| working | 04_evidence/follow_ups.json | Follow-up questions an earlier Evidence review raised |
| working | 03_read/coverage.json | Approved source coverage and limitations |
| mechanical | 03_read/documents.json | Python validates and copies source text |
| mechanical | 04_evidence/passage_index.json | Python keeps each passage's segment and offsets |

## Process

`passages.json` lists each source with its title, host, quality, and passages in reading
order. Each passage is `[passage_id, text]`. Some text of a source may have been left out.
`quality` is `off_topic` when Read found that a source's saved text does not match its title
and search preview, as when a site served its home page; quote such a source only for a passage
that truly bears on the question.

Select up to six NEW, useful passages using only their passage_id. Return a claim, kind
(supported, inference, or conflict), and a short explanation for each selection. Python
copies the exact passage text and its source/segment IDs, and assigns evidence IDs.
Never generate or retype quotations. Never use a search snippet as evidence.

`follow_ups.json` lists the follow-up questions (F1, F2…) the relay searched again for, and
`found_for` in `passages.json` marks the sources each search found. For every selection, list
in `answers` the follow-up IDs the passage helps answer; use [] when it answers none or no
follow-up is open. A source found for a follow-up can still answer a different question, and
a passage from an earlier source can answer a follow-up. In a follow-up round, prefer
passages that answer the follow-up questions; state in gaps any that remain unanswered.

Sources marked `reviewer_pick` were chosen by the reviewer. Select at least one passage from
each pick the task names, the one that bears most directly on the question; each pick allows one
passage more than six. If none of a named pick's passages bears on the question, do not quote it:
list it in `unusable_picks` with the reason. A claim that a passage has nothing relevant is a
gap, not evidence, and never answers a follow-up question. Prefer coverage across sources. Distinguish invention in a place from an inventor merely
born, educated, or employed there. Attribute institutional self-reports and research in
progress. Prior approved items and their IDs are retained unchanged during follow-up;
select only additional passages. State gaps instead of implying the small selection is
exhaustive. Propose at most two targeted follow-up queries when additional sources help.

## Outputs

`04_evidence/evidence.json` is authoritative and editable. `evidence.md` is a generated view.
`passages.json`, `passage_index.json`, `previous_evidence.json`, and `follow_ups.json` are not
editable handoffs. A reviewer may correct an item's `answers`.
`released_picks` lists reviewer picks the Draft need not cite, each with a `reason` and `by`
(`model` for an `unusable_picks` entry, `reviewer` for one added by hand). Approving the review
accepts them; they reach the report's limitations.
There is one semantic follow-up round within shared budgets. Unperformed suggestions
remain visible as gaps. A later pass cannot silently rewrite approved records.

## Verify

Python rejects unknown passage IDs, unknown follow-up IDs in `answers`, a selection that
neither quotes nor lists a named pick, and a claim that the passage has nothing relevant, and
copies exact quotations. Approval also requires each pick with on-topic text to be quoted or
released with a reason, and rejects such non-answer claims. Reviewed edits are still
checked against saved source text. Exact matching does not prove the interpretation:
inspect claim scope, attribution, inference, and coverage before approval.
