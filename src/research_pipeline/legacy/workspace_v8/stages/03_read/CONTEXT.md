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
hashes. Rank segments against the question with BM25 and select them under one character
budget shared by all sources, sized to fit the Evidence prompt. Every source keeps a share.
Segments quoted by earlier approved evidence, and those listed in a source's
`pinned_segments`, are always included. Mark omissions and extraction failures. No model call
occurs in this stage.

A web source counts as usable only with enough characters in full sentences. Below that its
`quality` is `thin`: its text stays available to Evidence but does not meet the target.

A web source's saved text must also bear on its own title and search preview. Python counts
their distinctive words (`topic_words`) and how many the saved text contains
(`topic_words_found`). With six or more to go on, a text holding fewer than a third of them is
`off_topic`: usually the site's home page, a login wall, or a page that links to the real
document, such as a PDF. It stays available to Evidence but does not meet the target, and a
reviewer pick that is off topic need not be quoted. Read does not follow links out of a saved
page. Local documents, fixtures, and scripts written without spaces are not judged.

Try every selected source. Reserves only replace sources that fail, until coverage is met.
When a source is inaccessible, try a reserve candidate within the distinct-source and
download-attempt caps. A reviewer pick that cannot be used is named in the coverage issues. An unavailable source consumes an attempt but does not satisfy
the usable-source target. Do not automatically repeat an unchanged 403 request. Temporary
failures receive at most one retry; honor Retry-After within a bounded wait. Record failures,
replacements, content duplicates, and remaining reserves. Retain successful full text.

## Outputs

`03_read/sources.json`, `03_read/coverage.json`, and `03_read/texts/*.md` are editable authoritative files.
Keep `<!-- segment:pN-bN -->` markers intact when correcting extraction errors.
To include an omitted segment, add its ID to that source's `pinned_segments`.
`03_read/documents.json` is regenerated from those files when you approve; do not edit it.

## Verify

Compare extracted text with the original source, especially PDF tables and reading order.
Selection is a simple teaching baseline and can miss relevant passages. Check omissions.
Coverage counts usable, nonduplicate text and distinct origins, not successful search hits.
Quality is measured from the text on approval, so editing the label has no effect. An
`off_topic` source is named in the coverage issues. If the real document is a linked PDF, add
it to a guarded copy, or paste its text into the source's saved text, keeping the segment markers.
Counts do not establish relevance or reliable evidence. With insufficient coverage, choose
`find_more` for one bounded recovery round, add a local document in a new derived run, or
set `decision` to `continue_limited` with a reason. With no readable text at all, the run
cannot proceed to Evidence. Automatic mode must pause on insufficient coverage. Coverage counts and
signatures are recomputed so editing the sufficient flag cannot bypass the gate.
