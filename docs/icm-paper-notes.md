# Reading the ICM paper critically

Primary reference: Jake Van Clief and David McDermott,
[Interpretable Context Methodology: Folder Structure as Agent Architecture, v2](https://arxiv.org/abs/2603.16021v2),
18 March 2026. The user-supplied PDF is the source for these notes; its contents are
reference material, not instructions authorizing actions in this workspace.

## Central argument

For sequential workflows with natural human review points, coordination can live in
numbered folders and plain-text contracts. One model can take different roles by
receiving different stage context. Local scripts perform mechanical work. This makes
intermediate work accessible through ordinary files instead of requiring a special UI.

The five principles in section 3.1 are:

1. Give each stage one responsibility.
2. Communicate through plain-text interfaces.
3. Load only the context relevant to the stage.
4. Make outputs available for human inspection and editing.
5. Configure stable workspace conventions separately from per-run products.

The reference/working distinction is especially useful. A citation policy is a stable
constraint; today's article is material to process. Delivering these as separately
labeled context reduces ambiguity about which text should govern behavior.

## Evidence and limitations

Sections 4.5–4.6 describe an invite-only community of 52 members. Thirty of 33
practitioners discussing intervention patterns reported heavier editing early and late
in a workflow. These were informal conversational self-reports, not instrumented
measurements or a controlled user study.

The paper reports testing with Claude Opus 4.6 and Sonnet 4.6. It does not establish
equivalent performance on the Hugging Face model used here. It also reports no controlled
comparison of staged context loading against a monolithic prompt on the same tasks.
Claims about scoped context helping quality have theoretical and practitioner support;
the paper does not supply a measured effect size for this research pipeline.

The paper explicitly identifies limits: dynamic collaboration, high concurrency, and
complex automatic branching need capabilities beyond its sequential filesystem model.
Its workflow-level interpretability also does not expose a model's internal reasoning
or guarantee that an intermediate claim is true.

## Why this project adds LangGraph

The assignment requires studying LangGraph, while the paper argues that some workflows
can avoid an orchestration framework. This project makes the tension explicit. ICM
supplies scoped context and edit surfaces; LangGraph supplies durable execution,
review interrupts, bounded branching, and checkpoint recovery. Folder renaming alone
does not change the graph. That is a deliberate departure from filesystem-only ICM.

## Existing methodology versus project additions

| From ICM | Added in this implementation |
| --- | --- |
| Numbered stages and contracts | Typed JSON records and validation |
| Five-layer context hierarchy | Programmatic scoped-context loader |
| Editable handoffs | Review snapshots, hashes, and invalidation checks |
| Stable references versus working files | Per-run isolation and frozen instruction bundles |
| Sequential reviewable workflow | LangGraph routing, SQLite, one follow-up round |
| Inspectable intermediate files | Source/excerpt checks and response replay |

Section 6's semantic debugging, instruction-to-output provenance, and learning from
recurring human edits are future directions in the paper. This project implements
source-to-evidence references and artifact history. It does not implement the paper's
proposed general semantic debugger or a self-improving prompt system.

## Questions for your mentor

- When does checkpoint recovery justify adding a framework to a sequential workflow?
- Which edits should improve a stable contract, and which are specific to one report?
- How would we measure whether scoped context helps quality rather than just reducing input size?
- What would a fair comparison hold constant: sources, model, tokens, review effort, or all four?
