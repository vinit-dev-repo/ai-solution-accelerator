# A04

Stub of `agent.runtime` (provides `agent.runtime` 0.1.0; requires `contracts.core`, `jobs.queue`, `llm.gateway`, `prompts.registry` and `tools.registry` as listed in `module.yaml`).

**Status:** stub behind the real interface, version 0.1.0. It is a one-step pass-through; the
loop, tools and model orchestration are not built.

## What it does, in plain words

The assistant answers a question by running a named skill, a piece of work such as "answer from
the documents". The runtime finds the skill, runs it once and passes back its answer. It is the
place where a run gets its identity, the `run_id`, which a caller can quote later.

Three promises hold:

1. **One step, bounded.** The skill gets a child context allowed one step, so it cannot start a
   loop of its own through this runtime.
2. **A missing skill is a normal answer.** An unknown skill name returns a failed Result with a code.
3. **Skill errors do not leak.** A skill that raises an exception returns `internal.error`, and
   its message is never returned to the caller.

## How it fits

![A04 overview: the caller, the runtime, the skill it runs, the retrieval module the skill calls, and the ports it declares but does not use|700](docs/a04-overview.svg)

M01 Conversation calls `run` (1). The runtime finds the registered `knowledge.answer` skill (2),
which B03 registers at start and which calls K04's `rag.answer` (3). The runtime then adds the
`run_id`. Four ports in `module.yaml` are declared but not used by the stub, so they are drawn faded.

## `run`, step by step

![UML sequence of one successful A04 run](docs/a04-run-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `Runtime.run` executes them.
The skill's own data comes back unchanged except for the `run_id` the runtime adds.

## Try it on its own

`examples/quickstart.py` registers a stand-in skill, runs it, and shows the missing-skill and
skill-failure cases. It needs no ports, no keys and no network.

```sh
uv run --no-sync python packages/a04/examples/quickstart.py
```

```text
success The trial lasts 30 days.
run_id starts with run-: True
resource.not_found
internal.error skill failed
```

In a solution, the manifest selects the module:

```yaml
  - { id: A04, version: 0.1.0 }   # from solutions/b03/solution.yaml
```

## Result codes

| Code | When |
|---|---|
| `resource.not_found` | the request names a skill that is not registered |
| `internal.error` | the skill raised an exception; the message is always `skill failed` |
| `validation.invalid_input` | `register_skill` gets a handler that is not callable |
| `resource.conflict` | `register_skill` is called twice with the same name |

A skill's own failed Result is returned as it is, with its own code.

- `run` is a pass-through: it calls the registered skill once, with a child context whose budget allows one step, and returns the handler's result, with a `run_id` the runtime assigns to every successful reply that carries a data object. There is no loop, no tool use and no model call.
- The full module adds the bounded execution loop, model and tool orchestration, interruption and resume, tool failure recovery, configurable system prompts with a tool allowlist, and a run trace with evidence references.
- Settings: `config.schema.json` (`default_skill`, default `knowledge.answer`). Override with `ACCEL__A04__<KEY>`.
- Providers: `default` (`src/accel_a04`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_a04/ports.py` | the `Agent` protocol and the request and reply TypedDicts |
| `src/accel_a04/__init__.py` | the pass-through runtime |
| `fixtures/a04-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
python -m pytest -q
```
