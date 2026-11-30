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

## Outputs

`03_read/sources.json` and `03_read/texts/*.md` are editable authoritative files.
Keep `<!-- segment:pN-bN -->` markers intact when correcting extraction errors.
`03_read/documents.json` is regenerated from those files when you approve; do not edit it.

## Verify

Compare extracted text with the original source, especially PDF tables and reading order.
Selection is a simple teaching baseline and can miss relevant passages. Check omissions.
