# Mentor walkthrough

Allow roughly 15 minutes for the demonstration, plus discussion.

1. **State the problem.** A topic-agnostic research workflow should show its sources,
   intermediate decisions, and uncertainty, while remaining easy to rerun and modify.
2. **Explain the design.** Show the architecture diagram. Identify the ICM context layer
   and the LangGraph execution layer. Explain the paper's filesystem-only alternative
   and why this assignment uses a hybrid.
3. **Run a guided fixture.** Use `uv run --no-editable research demo`. State clearly that
   it is scripted and uses synthetic teaching sources. Show the scope output and contract.
4. **Make a human edit.** Change the scoped question wording or an evidence claim at its
   gate. Approve and show that the next stage consumes the edited file.
5. **Trace a finding.** Open the completed report, follow a citation into evidence, locate
   its source segment, and compare it with the source text. Explain what exact matching
   proves and what still requires judgment.
6. **Demonstrate recovery.** Close and restart the terminal command between reviews.
   Show the same run ID and persisted stage. Point out that generation and review are
   separate graph nodes.
7. **Replay.** Run `uv run --no-editable research replay RUN_ID` on a completed run. Show
   identical report content and zero external requests. Explain what would cause a strict
   cache miss.
8. **Show another domain.** Open the urban-tree fixture and its fictional-source banner.
   Explain that the same interfaces support real sources in live mode, while this fixture
   makes no scientific claim about tree cooling.
9. **Discuss limits.** Show the audit and evaluation rubric: source coverage, lexical
   selection, PDF reading order, shared-model review, provider availability, and human effort.
10. **Show live status honestly.** If you have completed a live run, show its manifest and
    actual account usage. Otherwise, identify live validation as the next learning step.

Questions to prepare for: Why LangGraph? Why not several agents? Why no vector database?
Which parts are deterministic? Where can a human intervene? Which finding would you trust
least, and what additional evidence would change your assessment?
