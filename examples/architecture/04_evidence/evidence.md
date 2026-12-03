# Evidence table

Edit evidence.json; this Markdown view is regenerated.

## E1

**supported**: The ICM teaching note describes explicit stage responsibilities through numbered folders and Markdown contracts.

> ICM organizes sequential work into numbered stage folders, with Markdown contracts that specify inputs, processing, and outputs.

Source: [Sdace017957e6](../03_read/texts/Sdace017957e6.md), segment `p1-b2`.

Scripted teaching interpretation, reviewed to attribute the claim to the authored fixture rather than an independently read primary paper.

## E2

**supported**: Separating stable references from working files creates a visible human edit surface.

> Stable reference material is separate from run-specific working artifacts. Humans can edit intermediate files before the next stage reads them.

Source: [Sdace017957e6](../03_read/texts/Sdace017957e6.md), segment `p1-b3`.

Scripted teaching interpretation; requires human review.

## E3

**inference**: The paper's reported experience does not establish a measured quality advantage for this Hugging Face implementation.

> The ICM paper reports informal practitioner experience rather than a controlled comparison. Its described implementations used Claude models.

Source: [Sdace017957e6](../03_read/texts/Sdace017957e6.md), segment `p1-b4`.

Scripted teaching interpretation; requires human review.

## E4

**supported**: LangGraph supplies explicit execution state and persistence.

> LangGraph models execution as state, nodes, and edges. Checkpointers preserve execution state between invocations.

Source: [Sb2eb14b2b7e6](../03_read/texts/Sb2eb14b2b7e6.md), segment `p1-b2`.

Scripted teaching interpretation; requires human review.

## E5

**supported**: Separating generation from review avoids repeating generation when an interrupt resumes.

> An interrupt pauses execution for outside input. Resuming restarts the interrupted node, so completed generation belongs in a separate node.

Source: [Sb2eb14b2b7e6](../03_read/texts/Sb2eb14b2b7e6.md), segment `p1-b3`.

Scripted teaching interpretation; requires human review.

## E6

**inference**: A hybrid can use ICM for inspectable context and LangGraph for execution control.

> Using LangGraph with ICM is a hybrid design choice. Folder contracts organize context while the graph controls routing and recovery.

Source: [Sb2eb14b2b7e6](../03_read/texts/Sb2eb14b2b7e6.md), segment `p1-b4`.

Scripted teaching interpretation; requires human review.
