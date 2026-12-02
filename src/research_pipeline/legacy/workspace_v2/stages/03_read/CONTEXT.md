# Read — ICM layer 2

## Inputs

| Role | Path | Use |
| --- | --- | --- |
| reference | references/research-policy.md | Source data boundary |
| working | 02_discover/sources.json | Approved source inventory |
| working | brief.json | Question for lexical segment selection |

## Process

Deterministic Python reads snapshotted local inputs or downloads public HTTP(S) sources.
Normalize text into page/paragraph chunks, preserve markers, retain raw bytes, and record
hashes. Select source segments using lexical overlap with the question under the character
limit. Mark omissions and extraction failures. No model call occurs in this stage.

When a source is inaccessible, try a reserve candidate within the distinct-source and
download-attempt caps. An unavailable source consumes an attempt but does not satisfy
the usable-source target. Do not automatically repeat an unchanged 403 request. Temporary
failures receive at most one retry; honor Retry-After within a bounded wait. Record failures,
replacements, content duplicates, and remaining reserves. Retain successful full text.

## Outputs

`03_read/sources.json`, `03_read/coverage.json`, and `03_read/texts/*.md` are editable authoritative files.
Keep `<!-- segment:pN-bN -->` markers intact when correcting extraction errors.
`03_read/documents.json` is regenerated from those files when you approve; do not edit it.

## Verify

Compare extracted text with the original source, especially PDF tables and reading order.
Selection is a simple teaching baseline and can miss relevant passages. Check omissions.
Coverage counts usable, nonduplicate text and distinct origins, not successful search hits.
Counts do not establish relevance or reliable evidence. With insufficient coverage, choose
`find_more` for one bounded recovery round, add a local document in a new derived run, or
set `decision` to `continue_limited` with a reason. Zero usable documents cannot proceed
to Evidence. Automatic mode must pause on insufficient coverage. Coverage counts and
signatures are recomputed so editing the sufficient flag cannot bypass the gate.
