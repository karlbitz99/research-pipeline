# Glossary

| Term | Meaning here |
| --- | --- |
| Agent | A model-guided system that can select actions; this project permits one bounded search-routing decision |
| Workflow | An explicit sequence or graph of processing steps |
| Node | A function that performs one graph step and returns state updates |
| Edge | A permitted transition between nodes |
| State | Small control values shared by graph steps |
| Tool | A bounded application capability, such as search or document fetching |
| Context | Instructions and input material sent to a model for a particular call |
| Context engineering | Deciding which information is supplied, how it is separated, and when it is loaded |
| ICM | Interpretable Context Methodology: filesystem organization and text contracts for reviewable workflows |
| Contract | A stage's declared inputs, process, outputs, and verification rules |
| Handoff | An authoritative file consumed by a subsequent stage |
| Checkpoint | Saved execution state used to continue a graph |
| Interrupt | A durable pause awaiting outside input |
| Generation | A new execution attempt created by rerunning a stage |
| Provenance | The recorded path connecting a finding with source material and transformations |
| Evidence item | A claim, interpretation label, source ID, segment ID, and exact supporting excerpt |
| Inference | An interpretation that goes beyond directly stated source text |
| Mechanical validation | Checks such as schema validity, reference existence, or exact excerpt matching |
| Semantic review | Assessment of whether the evidence actually warrants the language used |
| Fixture | A controlled teaching/test example with scripted inputs and responses |
| Replay | Execution using only recorded responses and saved human reviews |
| Live repeatability | Repeating the same procedure and settings; new results can still differ |
