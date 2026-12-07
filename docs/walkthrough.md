# Walkthrough

A tour of Research Relay in about 15 minutes, plus questions. Use it to show the project to
someone else or to learn it yourself. Everything except the last step works offline, with
no keys.

1. **State the problem.** A research workflow that works for any topic should show its
   sources, intermediate decisions, and uncertainty, while staying easy to rerun and modify.
2. **Explain the design.** Show the architecture diagram. Point out the ICM context layer
   and the LangGraph execution layer. Explain the paper's files-only alternative and why
   this project uses a hybrid.
3. **Run a guided fixture.** Use `uv run --no-editable research demo`, or start the
   dashboard and choose **Try demo** under **Practice laps**. Say clearly that the demo is
   scripted and uses synthetic teaching sources. Show the scope output and its contract.
4. **Make a human edit.** Change the scoped question's wording or an evidence claim at its
   gate. Approve it and show that the next stage uses the edited file.
5. **Trace a finding.** Open the completed report, follow a citation to its evidence,
   find its source segment, and compare it with the source text. Explain what exact
   matching proves and what still needs judgment.
6. **Show recovery.** Stop and restart the command between reviews. Show that the run ID
   and the stage it was at are unchanged. Point out that generation and review are
   separate graph nodes.
7. **Replay.** Run `uv run --no-editable research replay RUN_ID` on a completed run. Show
   that the report content is identical and no external requests were made. Explain what
   would cause a strict cache miss.
8. **Show another domain.** Open the urban-tree fixture and its fictional-source banner.
   Explain that the same interfaces handle real sources in live mode, and that this
   fixture makes no scientific claim about tree cooling.
9. **Discuss limits.** Show the audit and the evaluation rubric: source coverage, lexical
   selection, PDF reading order, using the same model to review, provider availability,
   and the human effort involved.
10. **Be honest about live runs.** If you have finished a live run, show its manifest and
    the account usage it actually took. Otherwise, name live validation as the next step.

Questions people often ask: Why LangGraph? Why not several agents? Why no vector database?
Which parts are deterministic? Where can a person step in? Which finding would you trust
least, and what extra evidence would change your mind?
