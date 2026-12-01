# A07

Stub of `ai.guardrails` (provides `ai.guardrails` 0.1.0; requires `contracts.core`, `authz.policy`, `llm.gateway` and `tools.registry` as listed in `module.yaml`).

**Status:** stub behind the real interface, version 0.1.0. It implements the policy hook and runs the citation check only. Requests and actions are always allowed.

## What it does, in plain words

An assistant that quotes company documents must not give an answer whose sources do not exist. A07 is the check that catches this. Each source passed to the model has a number, and the model marks each claim with that number, for example `[1]`. A07 reads the reply and checks that every number points at a real source. If a number is zero, too high, negative, or the source list is missing, the reply is refused before the user sees it.

Two promises hold for this stub:

1. **The check reads only the reply and the list of source ids.** It never reads the text of a source and never calls the model, so an answer cannot talk its way past the check.
2. **Requests and actions are always allowed.** Only the citation rule can deny, so a refusal always has one clear reason: `citation_invalid`.

## How it fits

![A07 overview: the gateway that asks the hook, the wiring that binds it, the hook's checks, the port it implements and its decision|700](docs/a07-overview.svg)

The numbers follow one reply. A01 asks the hook to check each request before the model runs (1) and each reply after it (2). B03 wiring binds the hook into A01 once, when the solution starts. The hook returns a decision: allowed, or denied with a reason.

## The citation check, step by step

![UML sequence of the A07 citation check|700](docs/a07-citation-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `Guardrails.check_response` runs them. A reply that is denied makes A01 return `policy.blocked`, with the reason carried as `cause_code` (see Result codes).

## Try it on its own

`examples/quickstart.py` runs A07 alone. It needs no model, no database and no network.

```sh
uv run --no-sync python packages/a07/examples/quickstart.py
```

```text
cited answer               {'allowed': True}
marker past the evidence   {'allowed': False, 'reason': 'citation_invalid'}
no markers                 {'allowed': True}
request (always allowed)   {'allowed': True}
```

In a solution, A07 is not constructed by hand. The solution manifest selects it and C02 binds its ports. The line from `solutions/b03/solution.yaml`:

```yaml
  - { id: A07, version: 0.1.0 }
```

## Result codes

A07 returns a decision, not a C01 Result. Its codes are the reason on a denial, and the code a caller sees from A01:

| Code | When |
|---|---|
| `citation_invalid` (reason) | a `[n]` marker is 0, negative, or larger than the number of evidence ids; or `evidence_ids` is not a list; or `text` is not a string (when both keys are present) |
| `policy.blocked` (A01 result) | A01 turns any denial into this code with the message `response blocked by policy` or `request blocked by policy`; the reason is carried as `cause_code` (for example `citation_invalid`), since it is a plain code |

## What it does

- Implements the `PolicyHook` port. `check_request` and `check_action` allow. `check_response` runs the citation check on responses with `text` and `evidence_ids`: each `[n]` marker must be a 1-based index into the supplied evidence ids, otherwise the decision is denied with reason `citation_invalid`.
- The hook never imports or calls A01 (which would form a cycle) and never reads the content of evidence.
- The full module adds untrusted-input classification and an injection test set, PII detection and redaction, content and domain rules, model and data residency limits, tool-call budgets, and safe fallback events.
- Settings: `config.schema.json` (none yet). Providers: `default` (`src/accel_a07`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_a07/__init__.py` | the guardrail hook |
| `src/accel_a07/ports.py` | re-export of the `PolicyHook` port from C01 |
| `fixtures/a07-04/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |
| `docs/` | the two pictures and their sources in `docs/src/` |
| `examples/quickstart.py` | the module running alone |

## Run the tests

```sh
python -m pytest -q
```
