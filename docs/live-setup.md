# Live setup and cost controls

Live use works: runs have finished end to end with real Hugging Face and SerpApi calls (see
[Project status](../README.md#project-status)). That shows the connections work, not that the
research is good. Your own accounts are verified only when
your own run succeeds. The tests use mocked service responses; fixtures use no service.

## Credentials

For guided setup, first create a fine-grained token at
[Hugging Face token settings](https://huggingface.co/settings/tokens), enable
**Make calls to Inference Providers**, and confirm inference credits are available.
Obtain the search key from [SerpApi API key settings](https://serpapi.com/manage-api-key).
Then run this in your own Terminal window:

```sh
uv run --no-editable python scripts/configure_keys.py
```

`./scripts/start.sh` offers to run this helper when `.env` has no keys yet. The helper
prompts for each key with hidden input. Pasting may show no characters;
press Enter after each key. It preserves other settings, saves `.env` atomically with
owner-only permissions, and refuses input if the terminal cannot hide it. The script
does not contact either service. Keep the key values out of chat and screenshots.

Check that uv can load both saved credentials without printing their values:

```sh
uv run --env-file .env --no-editable research doctor
```

Expected: `HF_TOKEN: set` and `SERPAPI_API_KEY: set`. Presence does not verify permissions,
credits, quota, or model compatibility; those are checked by actual live requests.

### Other ways to configure

With the same token and key, you can set them in your terminal instead. Don't put their
real values in version-controlled files:

```sh
export HF_TOKEN='YOUR_TOKEN'
export SERPAPI_API_KEY='YOUR_KEY'
export HF_MODEL_ID='Qwen/Qwen3-32B:deepinfra'
export HF_PROVIDER='auto'
uv run --no-editable research doctor
```

Alternatively, copy `.env.example` to `.env`, fill the values, and use uv's explicit loader:

```sh
uv run --env-file .env --no-editable research doctor
uv run --env-file .env --no-editable research run "YOUR QUESTION" --mode live --max-sources 3 --max-search-calls 2 --max-model-calls 8
```

Confirm credits and quota in those accounts before the live run. The doctor verifies
presence, not account access.

`.env.example` documents variable names; the program does not automatically load `.env`.
The doctor prints presence, never the values. API tokens are used only by their service
clients, not inserted into model prompts. Credentials and token-like provider metadata
are redacted before response recording. Recordings still contain your research documents
and prompts, so treat the run directory as private working data.

Hugging Face's [billing documentation](https://huggingface.co/docs/inference-providers/en/pricing)
currently says free accounts need purchased inference credits. SerpApi's
[pricing page](https://serpapi.com/pricing) lists its current free-search allowance.
Verify your own account limits; no purchase, subscription, or credit top-up is performed here.

## Model profile and compatibility

The tested configuration uses model `Qwen/Qwen3-32B:deepinfra`, SDK provider `auto`,
temperature `0.2`, and 4,000 maximum output tokens per model request. An earlier limit of
2,000 cut off Evidence replies; see the [incident write-up](history/evidence-debug.md). The SDK's `auto`
selection sends chat requests to Hugging Face's unified router; the `:deepinfra` suffix
pins the actual provider. It does not allow replacement by a different provider.
[Routing documentation](https://huggingface.co/docs/inference-providers/en/routing)

On 1 December 2026, the authenticated router catalog advertised DeepInfra with structured
output support for Qwen/Qwen3-32B. The older provider-specific SDK route returned HTTP
400 (model not supported), even though the public Hub mapping listed it. This profile
uses the documented unified route instead. The setup helper adds it when settings are
absent, and preserves existing settings. `.env.example` contains this profile, and the
dashboard uses it by default. **The command line does not:** without `HF_MODEL_ID` and
`HF_PROVIDER`, it uses `Qwen/Qwen3-32B` on provider `cerebras`. Load `.env` to avoid that.

Hugging Face's [structured-output example](https://huggingface.co/docs/inference-providers/en/guides/structured-output)
demonstrates the model and JSON-schema interface. A public catalog entry establishes
advertised availability, not authenticated schema compatibility. The first scope
request checks that combination before any search requests occur.

Override explicitly if that pair is unavailable:

```sh
uv run --no-editable research run "YOUR QUESTION" --mode live --model MODEL_ID --provider PROVIDER
```

You can also set `HF_MODEL_ID` and `HF_PROVIDER`. CLI options take precedence. There is
no automatic model fallback. The manifest records the requested profile, and model
recordings include the returned model identifier and reported token usage.

## First live run

The simplest way is the dashboard. Start it with your keys, then enter a question:

```sh
uv run --env-file .env --no-editable python dashboard/server.py
```

For a small first run from the command line:

```sh
uv run --env-file .env --no-editable research run "When do LangGraph and ICM help a research workflow?" --mode live --provider auto --model Qwen/Qwen3-32B:deepinfra --input /path/to/2603.16021v2.pdf --max-sources 3 --max-search-calls 2 --max-model-calls 8
```

Review each stage. Hugging Face becomes verified for that run after a schema-valid live
response; SerpApi becomes verified after a successful live search response. A completed
report still needs human assessment. Integration verification means that a request
succeeded, not that the chosen model is good at the research task.

## Limits and retries

| Limit | Default |
| --- | --- |
| Search attempts | 5 across the whole run |
| Model attempts | 16 across the whole run; 8 in the dashboard |
| Download attempts | 8 across the whole run |
| Usable sources to aim for | 3 |
| Candidate pool | 10 |
| Processed source inventory | 8, local inputs first |
| Output tokens per model reply | 4,000, sized for three research questions |
| Output token ceiling | 8,000 (at most 16,000). Evidence and Draft grow toward it by a third for each research question beyond three; see [reply budget](operations.md#reply-budget) |
| Source-recovery rounds after Read | 1 |
| Follow-up rounds after Evidence | 1 |
| Full declared model context | 60,000 characters |
| Source text sent to Evidence | One budget shared by all sources, sized from the room left in the context |
| Download size | 10 MB per resource |
| Network timeouts | 20 seconds per source socket operation; 30 search; 60 inference |

The text budget is shared like this. Passages quoted by approved evidence, pinned segments,
and each source's best segment go first. Half of the room, up to 6,000 characters per source,
is then split evenly. The rest goes to the best remaining segments from any source.

These are character and request limits, not exact input-token or dollar budgets.
Provider billing is authoritative. Transient model, search, and download failures receive at
most two attempts, and malformed model JSON also receives at most two attempts. Every
actual attempt consumes budget. Successful cached responses consume no new request.
Source failures are recorded and surfaced; use a rerun or new source to recover.

CLI controls on `run` are `--max-search-calls`, `--max-model-calls`, `--max-fetch-calls`,
`--max-sources`, `--target-sources`, `--candidate-pool`, `--max-output-tokens`, and
`--min-source-prose`. `rerun` can explicitly raise the cumulative limits. A source limit
is a cap on selected candidates, not a promise that every selected page can be read.

Selected document text is sent to Hugging Face in live mode. Use public or otherwise
authorized material. The application does not access authenticated websites, execute
JavaScript, bypass paywalls, or perform OCR.
