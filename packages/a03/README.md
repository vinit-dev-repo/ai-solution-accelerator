# A03

Stub of `tools.registry` (provides `tools.registry` 0.1.0; requires `contracts.core`, `authz.policy` and `connectors.http` as listed in `module.yaml`).

**Status:** stub behind the real interface, version 0.1.0. It holds no tools and runs none.

## What it does, in plain words

A tool is something the assistant may do on purpose, such as look up an order, with a name, a
description and a risk category (read, write or sensitive). A caller asks the registry which tools
exist and asks it to run one by name. This build has no tools. The registry answers every request
honestly: no tools are listed, and any named tool is reported as not found.

Two promises hold for every build:

1. **Nothing runs by accident.** A call never reaches an external system in the stub.
2. **A missing tool is a normal answer.** It comes back as a failed Result with a code, not as an
   exception, so the caller can handle it.

## How it fits

![A03 overview: the agent runtime that declares the registry, the stub's two answers, and the two declared ports it does not use|700](docs/a03-overview.svg)

A04 Agent runtime declares `tools.registry` in its manifest, but no code in this build calls the
registry yet. The stub answers `list` with an empty list and `call` with `resource.not_found`. Its
declared `authz.policy` and `connectors.http` ports are faded because the stub does not use them.

## One call, step by step

![UML sequence of one A03 call against the stub](docs/a03-call-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `Registry.call` runs them. The
arguments are received and ignored. The lookup finds no tool, so nothing below it runs.

## Try it on its own

`examples/quickstart.py` lists the tools and calls one that does not exist. It needs no ports,
no keys and no network.

```sh
uv run --no-sync python packages/a03/examples/quickstart.py
```

```text
success 0 tools
failed resource.not_found
tool not found: search
```

In a solution, the manifest selects the module:

```yaml
  - { id: A03, version: 0.1.0 }   # from solutions/b03/solution.yaml
```

## Result codes

| Code | When |
|---|---|
| `resource.not_found` | `call` names any tool; the stub holds none |

`list` has no failure path in the stub: it always succeeds with an empty list.

- The stub is an empty registry: `list` returns no tools and `call` returns `resource.not_found` for every name, without executing anything.
- The full module adds typed tool schemas, argument and result validation, read/write/sensitive categories, permission checks, and recording of tool output as untrusted data.
- Settings: `config.schema.json`. Override with `ACCEL__A03__<KEY>`.
- Providers: `default` (`src/accel_a03`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_a03/ports.py` | the `Tools` protocol and `ToolDescriptor` |
| `src/accel_a03/__init__.py` | the stub registry |
| `fixtures/a03-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
python -m pytest -q
```
