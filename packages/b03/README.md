# B03: knowledge assistant solution module

`KnowledgeAssistant` is the solution's public surface: `ingest`, `delete`, `ask` and `evaluate`. The module is
configuration and wiring only. `create` connects the solution's modules and returns the assistant; it holds
no retrieval, storage or model logic of its own. The end-to-end behaviour, and the three variants, are in
`solutions/b03/README.md`.

- Provides `solution.knowledge_assistant` 0.1.0; requires `contracts.core`, `knowledge.ingest`, `knowledge.rag`,
  `channels.conversation` and `ai.evals` (see `module.yaml`).
- Wires, in order: the indexer on K01 (`on_ready`, `on_deleted`), the skill `knowledge.answer` on A04 (calls K04),
  the policy hook of A07 on A01, and three routes on C10. It refuses to start, naming the port, when any of the
  ports it needs is not bound.
- Every operation authorizes through C04 first. A denial, or a policy error, is a failed Result and nothing runs.
- Settings: `config.schema.json` (`evaluation_dataset`, the golden dataset that `POST /evaluate` runs).
  Override with `ACCEL__B03__<KEY>`.
- Routes: `POST /documents`, `DELETE /documents/{document_id}`, `POST /evaluate`. The conversation routes belong
  to M01 and check C04 themselves.

**Status:** built as the B03 walking skeleton, version 0.1.0. This package is wiring and the solution's
public surface only: the retrieval, storage, conversation and model logic is in the modules it connects.

## What it does, in plain words

A project's staff upload documents, ask questions and get answers that cite the documents they came from,
or an honest "I can't answer that" when the documents do not cover the question. This module is the front
door of that assistant. It offers four operations, and before each one it asks the permission module (C04)
whether the caller may do it. It also connects the other modules at start, so that uploads reach the index,
questions reach the answer pipeline, and an operator can run the golden set of test questions.

Three promises hold:

1. **A caller only reaches its own project.** The project comes from the caller's context, never from the request.
2. **Nothing runs without a yes.** A denial, or a policy error, is a failed Result and the operation stops there.
3. **A deletion reaches every place the document was kept.** The index drops its chunks, and the conversation
   memory and history drop the answers that cited it, before the delete returns.

## How it fits

![B03 overview: the callers, the four operations, the modules it wires, the data it touches and the evaluation report|700](docs/b03-overview.svg)

A user reaches the assistant through the routes, and an operator starts the evaluation. The numbers follow
the main paths: a question goes to the conversation service and its answer skill (2 and 3), and the indexer
writes to the index and the turn store (4). An evaluation run writes its report (5).

## One question, end to end

![UML sequence of one question answered end to end by B03|700](docs/b03-ask-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `assistant.py` and the wired modules run
them. The policy check comes first; the conversation service then reads the history, stores the question, and
asks the agent. The agent runs the `knowledge.answer` skill, which asks K04 for the evidence and answers from
it. The turn is stored before the result returns.

## Indexing one document

![UML sequence of one document ingested and indexed through the K01 listener](docs/b03-index-sequence.svg)

The document store calls the indexer synchronously. The indexer splits the document and encodes the chunks,
then writes them to the index. A failure in one of those steps is raised, and the document store reports a
failed job rather than a success. The same listener handles deletion: it removes the document's chunks, then
its cited turns, before the delete call returns.

## Try it on its own

This package has no standalone example: the solution needs the other modules bound before it can start, so a
small stand-in run would hide the wiring it is meant to show. The real run is the end-to-end suite of the
offline variant, from the repository root. It needs no network, no keys and no database:

```sh
uv run --no-sync pytest --tier e2e solutions/b03/tests -q -k offline
```

```text
e2e: 9 passed, 0 failed, 0 skipped, 22 deselected
gate no_failed_tests: pass (0 failed test(s))
9 passed, 22 deselected in 8.21s
```

The Docker demo (`docker compose -f solutions/b03/compose.yaml up -d --wait demo`, then the curl commands
in `solutions/b03/README.md`) is the run for a person to try the assistant in a browser.

In a solution, the module is selected by the manifest, and C02 binds the ports it needs:

```yaml
modules:
  - { id: B03, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `auth.forbidden` | C04 answers that the caller may not do this operation (`allowed` is not true) |
| `policy.blocked` | the policy check raises an error; the operation fails closed |
| `validation.invalid_input` | `evaluate` is called with no dataset path, and none is configured |
| `dependency.unavailable` | a start-up error, not a Result: `create` raises it and names every unbound port |

Other codes come from the wired modules and are returned unchanged. The indexer raises the code of a failed
embedding or index step as a `ContractError`, so the document store reports a failed job.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | settings |
| `src/accel_b03/assistant.py` | `KnowledgeAssistant`: the four operations and the C04 check |
| `src/accel_b03/indexer.py` | the K01 listener: index, and remove on delete |
| `src/accel_b03/http.py` | the three routes and their request checks |
| `src/accel_b03/wiring.py` | start-up wiring and the required-port check |
| `fixtures/B03-01/{valid,invalid}/` | result fixtures in the C01 format |
| `tests/unit/` | the assistant, the indexer, the routes and the wiring, with fakes (`fakes.py`) |
| `tests/contract/`, `tests/security/` | conformance and literal-secret scan |

## Run the tests

From the repository root, in the workspace environment:

```sh
uv run --no-sync pytest -q          # from packages/b03
uv run --no-sync python -m accel_contract_tools conformance packages/b03
```

The end-to-end checks that use these ports together are in `solutions/b03/tests/e2e`.
