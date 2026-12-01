# A01 llm.gateway

The LLM gateway for the B03 slice. It generates text with Claude (official `anthropic` SDK) and
embeds text with Voyage (through the I01 HTTP transport) or OpenAI (official `openai` SDK). Every
call goes through the same policy hook, budget, usage and error path. A `mock` provider runs the
same pipeline offline, with no keys.

**Status:** built at a working level for the B03 slice, version 0.1.0. The Claude, Voyage and
OpenAI adapters are tested offline with fakes; their live smoke tests need real keys and are
skipped without them.

## What it does, in plain words

Every question the assistant answers, and every document it indexes, passes through the LLM
gateway. The gateway is the one place that talks to a language model or an embedding service,
so the rules are the same everywhere:

1. **Nothing leaves without a policy check.** A policy hook (the A07 guardrails) must allow the
   request before it is sent and the reply before it is returned. With no hook bound, every
   call fails closed.
2. **Limits are enforced per call.** A call stops when it would exceed its token or cost budget
   or when its deadline has passed.
3. **Keys stay in the secrets store.** The key is read at call time and is never put in a
   result or an error message.
4. **Every provider call is counted.** Each call makes one usage event, with token counts and
   an estimated cost, so a solution can see what it spends. Costs are estimates, not invoices.

## How it fits

![A01 overview: callers, the gateway pipeline, the ports it uses and the providers it can call|700](docs/a01-overview.svg)

The numbers follow one answer. K04 Retrieval calls `generate` (1); the gateway asks the policy
hook to allow the request (2), reads the key from the secrets store (3), calls one provider (4)
and records the usage (5). K02 calls `embed` the same way for vectors. Read the arrows from the
left, the ports on the right and the providers at the bottom.

## `generate`, step by step

![UML sequence of one successful A01 generate call|700](docs/a01-generate-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `gateway.py` runs them.
Any failed check returns a `failed` Result at once, and nothing below it runs. The provider
call is the only step that leaves the process.

## Try it on its own

`examples/quickstart.py` runs the real gateway pipeline with a stand-in policy hook, telemetry
and provider. It needs no keys and no network.

```sh
uv run --no-sync python packages/a01/examples/quickstart.py
```

```text
success
The trial lasts 30 days.[1]
stand-in stand-in-model in=40 out=9 reconciled=False
usage events sent to telemetry: 1
policy.blocked
```

The last line is the same call with no policy hook bound: it fails closed.

In a solution, A01 is selected in the manifest. The offline variant uses the mock provider:

```yaml
  - { id: A01, version: 0.1.0, provider: mock }   # from solutions/b03/solution.yaml
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `validation.invalid_input` | the context is not valid, a message or `max_output_tokens` is malformed, the last message is not from the user, `purpose` is missing, `evidence_ids` is not a list of strings, a budget currency is not USD, or `embedding_provider` is not `voyage`, `openai` or `none` |
| `policy.blocked` | no policy hook is bound or it does not implement the hook, the hook refuses the request or the reply, or the provider declined the request (`refusal`). When the hook gives a plain code as its reason (for example `citation_invalid`), it is returned as `cause_code`; free-text reasons are dropped, and the message stays `request blocked by policy` or `response blocked by policy` |
| `budget.exceeded` | `max_steps` is below 1, the estimated or actual tokens exceed `max_tokens`, or the estimated cost exceeds `max_cost` |
| `timeout.deadline_exceeded` | the context deadline had already passed, or the provider call timed out |
| `rate_limit.exceeded` | the provider's rate limit was reached |
| `dependency.unavailable` | the provider could not be reached or returned a server error |
| `capability.unsupported` | `embed` is called with `embedding_provider: none` or on the mock, or a model other than the configured one is requested |
| `internal.error` | the provider rejected the configured key, no secrets store or credential is available, the embedding reply has the wrong shape, or any other failure (the message never carries provider text) |

Any other code is passed through from the secrets store when a credential cannot be resolved.

- Provides `llm.gateway` 0.1.0; requires `contracts.core`, `secrets.store`, `connectors.http`;
  optionally `ai.guardrails` (the policy hook; without it every call fails closed), `telemetry.core`
  (usage events) and `audit.sink`. A solution that builds A07 after A01 binds the hook with
  `Gateway.bind_policy_hook(hook)`; it can be bound once.
- Settings: `config.schema.json`. Override any key through the C02 layers: the project file or
  `ACCEL__A01__<KEY>` (for example `ACCEL__A01__EMBEDDING_MODEL=voyage-4-large`).
- Providers: `default` (`src/accel_a01`), `mock` (`mocks/accel_a01_mocks`).

## Config keys

| Key | Default | Allowed values |
|---|---|---|
| `model` | `claude-opus-5-5` | a Claude model ID from the claude-api skill table (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`, ...) |
| `effort` | `high` | `low`, `medium`, `high`, `xhigh`, `max` |
| `anthropic_api_key` | `secret://llm/anthropic` | a `secret://` reference |
| `embedding_provider` | `none` | `voyage`, `openai`, `none` (`none`: embed fails with `capability.unsupported`) |
| `embedding_model` | `""` (provider default: `voyage-4` for voyage, `text-embedding-3-small` for openai) | any model ID the chosen provider accepts, for example `voyage-4-large`, `voyage-4-lite` |
| `embedding_dimension` | `1024` | integer; Voyage accepts 256, 512, 1024, 2048 |
| `voyage_api_key` | `secret://llm/voyage` | a `secret://` reference |
| `voyage_endpoint` | `https://api.voyageai.com/v1/embeddings` | an `https://` URL on the I01 host allow-list |
| `openai_api_key` | `secret://llm/openai` | a `secret://` reference |
| `embedding_version` | `"1"` | string; reported with each embedding batch |
| `default_timeout_s` | `60` | number > 0; a context deadline lowers it per call |
| `pricing_version` | `2026-12-01` | string |
| `pricing` | Claude prices and `text-embedding-3-small` (0.02 per million input tokens) per million tokens | object: model ID to `{input_per_mtok, output_per_mtok}` as decimal strings; unlisted models estimate cost 0 |
| `abstention_text` | the DESIGN.md section 6 sentence | string; used by the mock; must match K04 and A08 |

## Behaviour that matters to callers

- `generate` and `embed` return a C01 `Result`. `usage` holds one `UsageEvent` per provider call,
  validated against `usage-event.schema.json`, and each is also sent to `Telemetry.usage` when bound.
  Costs are estimates (`reconciled: false`).
- Budgets from `ctx.budget` stop the call with `budget.exceeded`: `max_steps` below 1, a token
  estimate above `max_tokens`, a cost estimate above `max_cost`, and actual tokens above `max_tokens`
  after the call. Budgets are per call; the gateway keeps no running total.
- A deadline already passed is `timeout.deadline_exceeded`; otherwise the call timeout is the
  smaller of `default_timeout_s` and the time left. The SDK clients use `max_retries=0`.
- `LLMRequest.evidence_ids` (optional) is passed to `PolicyHook.check_response` as
  `{"text": ..., "evidence_ids": [...]}`. Absent means `[]`.
- Provider errors map to taxonomy codes without their text: rate limit, timeout, unavailable,
  invalid request. A rejected key is `internal.error`.
- `temperature` is not sent (current Claude models reject it); a request that sets it gets the
  warning `temperature_ignored`.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | settings of this module |
| `src/accel_a01/ports.py` | `LLM` protocol and request, response and capability types |
| `src/accel_a01/gateway.py` | the pipeline shared by every provider |
| `src/accel_a01/claude.py`, `voyage.py`, `openai_embed.py` | provider adapters |
| `mocks/accel_a01_mocks/` | offline extractive provider |
| `fixtures/a01-01/` | golden result and usage fixtures (`valid/`, `invalid/`) and a golden request case (`cases/`) |
| `tests/unit`, `tests/contract`, `tests/security` | offline tiers (no network) |
| `tests/integration/test_live_smoke.py` | live smoke tests, skipped unless their key is set |

## Run the tests

```sh
uv run --no-sync pytest -q                          # offline tiers
uv run --no-sync pytest -q --tier integration       # live smoke tests; each runs only if its key is set
```

The conformance kit: `uv run --no-sync python -m accel_contract_tools conformance packages/a01` from the repo root.
