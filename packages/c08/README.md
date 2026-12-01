# C08: jobs.queue (stub)

An in-process fake: `enqueue` runs the registered handler immediately in the caller's thread and
returns its Result. The job keeps the enqueuing project and actor, and its payload must be
JSON-serialisable so the same job could later cross a process boundary. Nothing is persisted
and nothing is retried.

**Status:** stub behind the real interface (`jobs.queue` 0.1.0), version 0.1.0. It is an
in-process fake: each job runs at once, in the caller's thread. No broker, no storage, no retry.

The full module adds a broker adapter, an outbox dispatcher and consumer inbox, job status with
leases and heartbeats, delayed jobs and concurrency quotas, dead-letter redrive, and graceful
cancellation (C08-02 to C08-07). The broker adapter is C08-02; this stub is its local fake.

## What it does, in plain words

When a document is stored or deleted, other parts of the assistant must react, for example by
dropping the old text from the search index. C08 is where those reactions are named as jobs.
A module registers a handler for a job name, and another module enqueues that name with some
data. In this stub the handler runs straight away and its answer goes back to the caller.

Three promises hold:

1. **A job keeps the caller's project and actor.** The handler receives the enqueuing context,
   and the payload cannot change either of them.
2. **The payload is plain data.** It is copied through JSON, so a handler cannot change the
   caller's dict, and the same job could later run in another process.
3. **The handler's Result is returned unchanged.** A failed or uncertain job reaches the caller
   as that Result, so the caller can decide what to do.

## How it fits

![C08 overview: K01 Ingestion enqueues a job, the queue checks it and runs the K01 handler in place, and the Result comes back; persistence.sql is declared but not used|700](docs/c08-overview.svg)

K01 Ingestion is the only module that registers and enqueues jobs. It registers two handlers,
`k01.document.ready` and `k01.document.deleted`, which call its listeners. Each time a document
is stored or deleted, K01 enqueues one of them. The dashed box is a port that C08 declares but
the stub does not use.

## One enqueue, step by step

![UML sequence of one successful enqueue in C08|700](docs/c08-enqueue-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `LocalJobQueue.enqueue` runs
them. A missing handler or a payload that is not JSON returns `failed` at once, and the handler
does not run.

## Try it on its own

`examples/quickstart.py` runs C08 alone. It needs no database and no network, and the stub uses
no ports, so there are no stand-ins.

```sh
uv run --no-sync python packages/c08/examples/quickstart.py
```

```text
success {'project': 'acme', 'chunks': 2}
no handler: resource.not_found
not JSON: validation.invalid_input
handler raised: internal.error
```

The module is chosen in a solution manifest. The real line from `solutions/b03/solution.yaml`:

```yaml
modules:
  - { id: C08, version: 0.1.0 }
```

## Result codes

Most failures come back as a C01 Result. Two checks in `register` raise an exception instead.

| Code | When |
|---|---|
| `resource.not_found` | `enqueue` with a job name that has no registered handler |
| `validation.invalid_input` | the payload is not an object, or is not JSON-serialisable; `register` with a name that is not a lower-case dotted identifier or a handler that is not callable (raised) |
| `resource.conflict` | `register` with a name that already has a handler (raised) |
| `internal.error` | the handler raised, or returned something that is not a Result; only the code is returned, never the exception text |

A handler's own `failed` or `uncertain` Result is passed back unchanged, with its own code.

## Provides and settings

- Provides `jobs.queue` 0.1.0. Requires `persistence.sql` as declared in `module.yaml`; the in-process stub does not use it.
- Settings: `config.schema.json` (none yet). Override with `ACCEL__C08__<KEY>`.
- Provider: `default` (`src/accel_c08`). It is the only provider.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c08/ports.py` | `JobQueue` protocol and handler type |
| `src/accel_c08/__init__.py` | local queue, `create`, `health` |
| `fixtures/c08-02/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (offline) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
