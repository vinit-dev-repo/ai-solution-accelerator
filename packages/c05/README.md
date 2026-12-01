# C05: secrets.store (stub)

Resolves `secret://` references from environment variables. `secret://a/b` maps to
`ACCEL_SECRET_A_B` (the C02 `EnvSecretResolver` rule) unless `env_map` names another variable
for that reference; a missing variable is a failed result, never an empty secret. Values are
returned as `SecretValue`, which redacts itself in `repr`, `str` and `format` and cannot be
pickled or copied. The stub refuses to start when `environment` is `production`, and a store
built for `production` returns a failed `policy.blocked` result from every `resolve`.

The full module adds the managed vault adapters, token storage with refresh locking,
per-client and per-connector scoping, rotation, revocation and health checks (C05-01, C05-03
to C05-05). Redaction from errors, traces and fixtures (C05-06) is already enforced here.

**Status:** stub behind the real interface. It reads secrets from environment variables only. The
managed vault adapters and rotation are not built yet.

## What it does, in plain words

Some modules need a secret, such as a model's API key or a database connection string. The secret
must never sit in a settings file or in the code. Settings name it instead, with a reference such as
`secret://llm/anthropic`, and C05 turns that reference into the real value when the module asks for it.
C05 promises three things:

1. **A reference, never a literal.** A plain value where a reference should be is refused, so a key
   cannot be pasted into a file by mistake and still work.
2. **Missing means missing.** An unset or empty variable is a failed result, never an empty value
   that would look valid.
3. **The value is hard to leak.** The value is wrapped so that printing, logging, formatting, pickling
   or copying it shows `<redacted>` or fails. Only an explicit `reveal()` gives the text.

## How it fits

![C05 overview: the modules that ask for secrets, the store and its checks, the environment it reads and the production refusal|700](docs/c05-overview.svg)

The numbers follow one lookup. A caller asks for a reference (1). The store reads the matching
variable (2 and 3) and wraps the value. The production refusal is a separate rule, shown on the right.

## One resolve, step by step

![UML sequence of one resolve call in C05, from the reference to the wrapped value|700](docs/c05-resolve-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `EnvSecretStore.resolve` runs them.
A missing variable stops at step 4 with `resource.not_found`; no value is ever returned in that case.

## Try it on its own

`examples/quickstart.py` resolves four references against a small dictionary of environment values.
It needs no vault and no network. The values in it are made-up examples.

```sh
uv run --no-sync python packages/c05/examples/quickstart.py
```

```text
found: success <redacted> | reveal() length: 16
mapped: success
missing: resource.not_found
literal value: validation.invalid_input
production: policy.blocked
```

In a solution, C02 builds the store from the manifest. The B03 solutions list it like this:

```yaml
  - { id: C05, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `validation.invalid_input` | the reference is not a `secret://` path (a literal value is refused), or an `env_map` entry is malformed |
| `resource.not_found` | the variable is missing or empty |
| `policy.blocked` | `environment` is `production`: refused at start-up by `create`, and on every resolve from a store built directly for production |

- Provides `secrets.store` 0.1.0, requires `config.composition` and `contracts.core` (see `module.yaml`).
- Settings: `config.schema.json` (`environment`, `env_map`). Override with `ACCEL__C05__<KEY>`.
- Provider: `default` (`src/accel_c05`). It is the only provider.
- Naming: `secret://<path>` maps to `ACCEL_SECRET_<PATH>`. Every character outside `[A-Za-z0-9]` becomes `_` and the path is upper-cased, so `secret://a/b` maps to `ACCEL_SECRET_A_B`. This is the rule C02's `dev_env_var_name` uses; a unit test checks that the two agree.
- `env_map`: a listed reference uses the named variable instead. Names must match `^[A-Za-z_][A-Za-z0-9_]*$` (checked by the schema and at start).
- `environment`: `development`, `staging` or `production`, the values of the solution manifest (`contracts/schemas/v0/solution-manifest.schema.json`). Factories cannot read the solution environment, so the solution passes it here. Refusals use `policy.blocked` from `contracts/error-codes.json`.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c05/ports.py` | `SecretStore` protocol and `SecretValue` |
| `src/accel_c05/__init__.py` | environment-backed store, `create`, `health` |
| `fixtures/c05-02/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (offline) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
