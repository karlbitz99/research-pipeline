# Learning journal template

Copy this entry for each milestone or experiment. Use your own words; completed code
and documentation do not establish that you understand the system until you can explain it.

## Entry

- Date and milestone:
- Research question and run ID:
- What I expected:
- What I observed:
- One artifact and its upstream input:
- One concept I can now explain without looking it up:
- One failure or misleading output:
- How I traced it to a stage:
- Whether I changed this run's output or a stable contract, and why:
- Remaining uncertainty:
- A question I still have:

## Before explaining it to someone

Explain the five ICM layers, a LangGraph node/edge/state transition, interrupt recovery,
the difference between source evidence and snippets, and why replay is stronger than
asking a live model the same question again. If any explanation feels vague, revisit
the corresponding artifact and code rather than memorizing terminology.

## Assistant investigation: follow-up context, 1 December 2026

A second Evidence pass rewrote quotations and broadened claims that had already been
corrected. The review snapshot preserved the edits, but the Evidence contract did not
include that snapshot in its declared working context. ICM makes context explicit; a saved
file does not enter a prompt unless the loader supplies it. LangGraph preserved execution
and review history while correctly routing a new pass.

Assistant recovery restored the approved records, added one attributed finding from a new
PDF passage, and left six mechanically valid records for independent user review. This is
not the learner's completed exercise. Compare the two Evidence snapshots and explain which
wording changes affect literal provenance, which affect semantic support, and how an
approved ledger or deterministic passage IDs could change the next design.

## Assistant implementation: automatic reports, 1 December 2026

A prompt asking for report sections did not reliably produce valid Markdown or exact
quotations. The new default moves those responsibilities into deterministic code: the
model chooses passage IDs and returns cited prose fields; Python copies source strings,
builds sections and references, and checks the reviewed handoffs. Prior approved Evidence
is explicitly loaded during follow-up rather than assumed to persist in model memory.

Exercise: run either demo, find a supporting paragraph in `traceability.json`, follow its
Evidence ID to the saved passage and original source metadata, then edit the narrative at
Draft review and resume. Explain why its changed wording still needs semantic review even
when exact quote checks pass. Compare a new schema-3 run with a saved schema-2 run: why does
strict replay preserve the old generator, while an explicit new copy uses the new contract?
