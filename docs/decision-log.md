# Architecture decisions

| Decision | Reason | Tradeoff |
| --- | --- | --- |
| LangGraph plus ICM | Satisfy the framework assignment while making context and handoffs visible | More code than filesystem-only ICM |
| Local CLI first | Keep learning focused on workflow and evidence | No browser review interface |
| Python 3.11 and uv lock | Familiar ecosystem with a repeatable environment | Python minor version intentionally constrained |
| One role at a time | Make stage behavior easy to inspect | No concurrent agent collaboration |
| Separate review nodes | Interrupt resume cannot repeat prior generation inside that node | More explicit graph nodes |
| JSON records, Markdown prose | Validate machine inputs while keeping narrative editable | Generated views must be distinguished from handoffs |
| SQLite for control state | Persist progress between terminal invocations | Single-user local storage |
| Public fetcher with pinned addresses | Bound source access and reject private-network redirects | Some websites and nonstandard ports are unsupported |
| Simple lexical segment selection | Make retrieval mechanics explainable | Relevant passages can be missed |
| One follow-up round and small caps | Bound cost and prevent endless searching | Gaps can remain unresolved |
| Scripted synthetic fixtures | Teach and test without keys or claimed live research | Offline runs cannot establish model quality |
| Strict response replay | Fail visibly when evidence of a prior response is missing | Requires preserving recordings and review snapshots |
| Obsidian-compatible Markdown | Optional navigable notes with no proprietary storage | Graphify and hosted interfaces remain future work |

The initial model/provider pair is a configurable documented example, not a permanent
availability guarantee. Live scope checks compatibility and refuses silent fallback.

On 1 December 2026, Hugging Face's public catalog listed DeepInfra for Qwen/Qwen3-32B,
but the older provider-specific SDK route returned HTTP 400 (model not supported).
The authenticated unified-router catalog advertised the model with DeepInfra and schema
support. The setup profile therefore uses SDK provider `auto` and model
`Qwen/Qwen3-32B:deepinfra`: the router suffix pins the actual provider explicitly.
Saved offline examples retain their original settings and remain reproducible. Catalog
availability still requires an authenticated structured-response test before verification.

Future work should follow an observed need: better retrieval, independent semantic review,
OCR, Graphify export, or a browser interface. Avoid adding them merely to make the project
look more agentic. First measure where the current workflow fails the research task.
