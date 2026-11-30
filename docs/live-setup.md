# Live setup and cost controls

Live integration is implemented but remains unverified until a successful explicitly
selected live run. The tests use mocked service responses; fixtures use no service.

## Credentials

Create a Hugging Face token with inference permissions and a SerpApi account key.
Set them in your terminal without putting their real values in version-controlled files:

```sh
export HF_TOKEN='YOUR_TOKEN'
export SERPAPI_API_KEY='YOUR_KEY'
uv run --no-editable research doctor
```

Alternatively, copy `.env.example` to `.env`, fill the values, and use uv's explicit loader:

```sh
uv run --env-file .env --no-editable research doctor
uv run --env-file .env --no-editable research run "YOUR QUESTION" --mode live --max-sources 3 --max-search-calls 2 --max-model-calls 8
```

Create the token at [Hugging Face token settings](https://huggingface.co/settings/tokens)
with permission to call Inference Providers. Obtain the search key at
[SerpApi API key settings](https://serpapi.com/manage-api-key). Confirm credits and quota
in those accounts before the live run. The doctor verifies presence, not account access.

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

The initial profile is `Qwen/Qwen3-32B`, provider `cerebras`, temperature `0.2`, and
2,000 maximum output tokens per model request. This follows Hugging Face's
[structured-output example](https://huggingface.co/docs/inference-providers/en/guides/structured-output).
Provider availability changes. The first scope request uses a strict JSON schema and
acts as the compatibility check before any search requests occur.

Override explicitly if that pair is unavailable:

```sh
uv run --no-editable research run "YOUR QUESTION" --mode live --model MODEL_ID --provider PROVIDER
```

You can also set `HF_MODEL_ID` and `HF_PROVIDER`. CLI options take precedence. There is
no automatic model fallback. The manifest records the requested profile, and model
recordings include the returned model identifier and reported token usage.

## First live run

```sh
uv run --no-editable research run "When do LangGraph and ICM help a research workflow?" --mode live --input /path/to/2603.16021v2.pdf
```

Review each stage. Hugging Face becomes verified for that run after a schema-valid live
response; SerpApi becomes verified after a successful live search response. A completed
report still needs human assessment. Integration verification means that a request
succeeded, not that the chosen model is good at the research task.

## Limits and retries

| Limit | Default |
| --- | --- |
| Search attempts | 5 across the whole run |
| Processed source inventory | 8, local inputs first |
| Model attempts | 16 across the whole run |
| Follow-up rounds | 1 |
| Source content per model handoff | 6,000 selected characters per source |
| Full declared model context | 60,000 characters |
| Download size | 10 MB per resource |
| Network timeouts | 20 seconds per source socket operation; 30 search; 60 inference |

These are character and request limits, not exact input-token or dollar budgets.
Provider billing is authoritative. Transient model/search failures receive at most
two attempts, and malformed model JSON also receives at most two attempts. Every
actual attempt consumes budget. Successful cached responses consume no new request.
Source failures are recorded and surfaced; use a rerun or new source to recover.

CLI controls are `--max-search-calls`, `--max-model-calls`, and `--max-sources` on
`run`. Rerun can explicitly raise the cumulative search/model limits. A source limit
is a cap on selected candidates, not a promise that every selected page can be read.

Selected document text is sent to Hugging Face in live mode. Use public or otherwise
authorized material. The application does not access authenticated websites, execute
JavaScript, bypass paywalls, or perform OCR.
