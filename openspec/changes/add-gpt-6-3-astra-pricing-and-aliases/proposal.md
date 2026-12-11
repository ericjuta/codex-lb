## Why

OpenAI published `gpt-6.3-astra` on the public API, and it is announced for Codex. On 2026-12-11 the live Codex catalog did not list it yet and inference returned `model_not_found` for ChatGPT accounts. Requests for unknown slugs are already forwarded upstream, so the model works through the proxy the moment upstream serves it; without a price row it would then log as unpriced, Cursor suffix labels would not normalize, and `/v1/models` would lack an output budget.

## What Changes

- Add the `gpt-6.3-astra` price row and `gpt-6.3-astra*` alias from the published rate card.
- Add `gpt-6.3-astra` to the Cursor suffix base models and the 128K fallback output budget.

## Capabilities

### Modified Capabilities

- `api-keys`
- `responses-api-compat`

## Impact

No migration. No bootstrap catalog entry is added: bootstrap slugs must exist upstream, and the Codex-side context window, plans and minimal client version are unknown until the live catalog lists the model. The live registry refresh supplies them when it does.
