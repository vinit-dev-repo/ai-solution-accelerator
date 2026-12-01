# AI Solution Accelerator Framework

A kit of reusable, tested modules for building AI assistants that a business can trust:
answers that cite their sources, strict separation between customers' data, an audit trail,
and the freedom to change the AI model or the database by configuration.

Instead of building each assistant from scratch, a solution **selects modules in a manifest**
and the framework assembles them, checks that the safety baseline is present, and refuses to
start if it is not.

> **This is the public showcase.** It holds the documentation and diagrams of every module
> built so far, and the full source of three modules as samples. The complete framework is
> kept in a private repository. See [What is in this repository](#what-is-in-this-repository).

## What a client gets

| Need | How the framework meets it |
|---|---|
| Answers that can be checked | Every answer cites the passages it used. An answer with a missing or invented citation is replaced by "I cannot answer from the documents". |
| One customer never sees another's data | The project filter is part of the search statement itself, and a missing filter stops the query. |
| No lock-in to one AI vendor | Models, embeddings and stores are providers chosen in configuration. The same assistant runs offline with a mock model, on Claude with OpenAI embeddings, and on PostgreSQL with pgvector. |
| Safety that cannot be switched off by mistake | Identity, authorization, audit, telemetry, governance checks and guardrails form a baseline held in code. Configuration can add to it and can never remove from it. |
| Evidence, not promises | Each module ships with tests, a runnable example and diagrams drawn from its code. |

## How one question is answered

The first complete solution is a knowledge assistant: staff upload documents and ask
questions about them. This is the path of one question.

![From a question to an answer you can check](docs/workflow-answer.svg)

Follow the numbers. The answer is built only from passages found in that project's own
documents, and every citation is checked before the answer is shown. The note lists the three
places where the flow stops on purpose. The same path, call by call, is on the
[B03 page](packages/b03/README.md).

## How a solution is assembled

A solution is a short manifest that lists modules. The framework plans everything before it
builds anything, so a mistake is reported at start-up and never in front of a user.

![From a short manifest to a running assistant](docs/workflow-assemble.svg)

The red box is the refusal path: if a required safety module is missing, or a module needs
something that nothing provides, the assistant does not start. The details are on the
[C02 page](packages/c02/README.md).

## One assistant, three ways to run it

![One assistant, three ways to run it](docs/workflow-run-paths.svg)

Each panel is the same assistant. Amber marks what changed from the panel before it: first
the models, then the storage. Nothing in the code changes between them.

## Module catalogue

12 modules are built and 14 are minimal stand-ins ("stubs") behind the real
interface, enough to run the first solution end to end.

![The 26 modules of the first working slice](docs/workflow-module-map.svg)

Each link below opens the module's own page, with its diagrams and result codes.

| Module | What it is | State | Source here |
|---|---|---|---|
| [C02](packages/c02/README.md) | Configuration and assembly | Built | yes |
| [C03](packages/c03/README.md) | Identity | Stub |  |
| [C04](packages/c04/README.md) | Authorization and data boundaries | Built | yes |
| [C05](packages/c05/README.md) | Secrets | Stub |  |
| [C06](packages/c06/README.md) | Persistence and migrations | Built |  |
| [C07](packages/c07/README.md) | Object storage | Stub |  |
| [C08](packages/c08/README.md) | Job queue | Stub |  |
| [C09](packages/c09/README.md) | Audit trail | Stub |  |
| [C10](packages/c10/README.md) | HTTP API surface | Stub |  |
| [A01](packages/a01/README.md) | LLM gateway | Built |  |
| [A02](packages/a02/README.md) | Prompt registry | Stub |  |
| [A03](packages/a03/README.md) | Tools registry | Stub |  |
| [A04](packages/a04/README.md) | Agent runtime | Stub |  |
| [A05](packages/a05/README.md) | Conversation memory | Stub |  |
| [A07](packages/a07/README.md) | Guardrails | Stub |  |
| [A08](packages/a08/README.md) | Evaluations | Built |  |
| [K01](packages/k01/README.md) | Document ingestion | Built |  |
| [K02](packages/k02/README.md) | Chunking and embeddings | Built |  |
| [K03](packages/k03/README.md) | Vector search | Built | yes |
| [K04](packages/k04/README.md) | RAG answer pipeline | Built |  |
| [E01](packages/e01/README.md) | Telemetry | Stub |  |
| [E02](packages/e02/README.md) | Test kit | Built |  |
| [E05](packages/e05/README.md) | Governance checks | Stub |  |
| [I01](packages/i01/README.md) | Outbound HTTP connector | Stub |  |
| [M01](packages/m01/README.md) | Conversation service | Built |  |
| [B03](packages/b03/README.md) | Knowledge assistant (the solution) | Built |  |

The framework's design covers 64 modules; these 26 form the first working slice.

## Verified results

Measured on 1 December 2026, after the last code change:

| Check | Result |
|---|---|
| Python tests, offline tiers | 1,834 passed |
| Integration tests against PostgreSQL with pgvector | 46 passed |
| End-to-end tests of the assistant | 23 passed |
| The same suites inside the Docker image | 1,827 passed, 0 failed |
| Browser tests of the demo page (Playwright) | 10 of 10 |
| Golden question set with Claude and OpenAI embeddings | 14 of 14 |

What these numbers do not show: the golden set is 14 questions on a synthetic corpus, so it
proves the pipeline works, not answer quality on real documents. Nothing has been load-tested
yet, and the stub modules are not production implementations.

## Toolchain

Python 3.15 with uv, Node.js 26 with pnpm, TypeScript 7, PostgreSQL 18 with pgvector 0.8,
Docker, pytest, Playwright and ruff. One lockfile per language, so every machine builds the
same thing.

## What is in this repository

| Path | Contents |
|---|---|
| `packages/<id>/README.md` and `docs/` | The page and diagrams of each of the 26 modules |
| `packages/c02/` | Full source: the assembly runtime and the baseline rule |
| `packages/c04/` | Full source: authorization and data boundaries |
| `packages/k03/` | Full source: vector search on pgvector and in memory |
| `docs/` | The four workflow diagrams on this page, with their source scripts |
| `tools/diagrams/` | The renderer that draws every diagram from a source script |

Module pages mention examples and tests that live in the private repository for the modules
whose source is not published here.

## Licence

All rights reserved. This repository is published for evaluation only; see [LICENSE](LICENSE).
The code, documentation and diagrams may not be copied, used or redistributed without written
permission from the authors.
