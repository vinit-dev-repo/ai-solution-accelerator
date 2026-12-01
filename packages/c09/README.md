# C09: audit.sink (stub)

Implements the C01 `AuditSink` port as an append-only store. Each record is stamped with the
context's project, trace and a UTC time; invalid entries are refused and a failed write raises,
so the action being audited does not proceed without its record. There is no update or delete,
and `records(ctx)` returns only the caller's project. The store is in memory, or a C06
repository when `persistence.sql` is bound.

**Status:** stub behind the real interface (`audit.sink` 0.1.0), version 0.1.0. Append-only
with no integrity checks yet; the store is memory unless a database is bound.

The full module adds before/after references for approved writes, a searchable store with export,
access restriction and retention, tamper-evidence and integrity checks (C09-02 to C09-05). The
fail-closed write policy is already in place (C09-06).

## What it does, in plain words

An assistant that changes things, such as storing a document or sending a message, must leave a
trail: who did what, to what, and whether it was allowed. C09 keeps that trail. Each module
calls `record` with its action and outcome, and C09 adds the project, the trace and the time.

Three promises hold:

1. **No record, no action.** If a record cannot be written, the call raises, so the audited
   action does not go ahead without its trail.
2. **Records are never changed or removed.** There is no update or delete. A record is stored
   as a copy, so the caller cannot edit it afterwards.
3. **A project sees only its own records.** `records(ctx)` returns the caller's project only,
   oldest first.

## How it fits

![C09 overview: K01 Ingestion and M01 Conversation record actions into the sink, which checks each entry and stores it in memory or in the C06 repository|700](docs/c09-overview.svg)

K01 Ingestion and M01 Conversation service both call `record`. The sink checks the entry and
stamps it. It keeps the record in a memory list, or in a C06 repository when `persistence.sql`
is bound. The dashed box is a port that C09 declares but the stub does not call.

## One record, step by step

![UML sequence of one successful audit record in C09|700](docs/c09-record-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `AppendOnlyAuditStore.record`
runs them. An invalid entry raises before anything is written.

## Try it on its own

`examples/quickstart.py` runs C09 alone with memory storage. It needs no database and no network,
and there are no ports to stand in for.

```sh
uv run --no-sync python packages/c09/examples/quickstart.py
```

```text
acme sees: ['document.upload', 'document.delete']
globex sees: ['document.upload']
bad outcome: validation.invalid_input
```

The module is chosen in a solution manifest. The real line from `solutions/b03/solution.yaml`:

```yaml
modules:
  - { id: C09, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `validation.invalid_input` | the entry is not an object, `action` is missing or empty, `outcome` is not `allowed`, `denied` or `error`, `target` is not a string, `details` is not an object, or the entry is not JSON-serialisable (raised as `ContractError`) |
| `dependency.unavailable` | the C06 repository cannot be read for `records`, or a write fails when no other code is given (raised) |
| any code from the repository | a bound C06 repository refuses a write; the same code is raised, so the action does not go ahead |

Every failure in `record` is raised, never returned, so a caller cannot ignore it by mistake.

## Provides and settings

- Provides `audit.sink` 0.1.0. Requires `authz.policy`, `persistence.sql` and `contracts.core` as declared in `module.yaml`.
- Settings: `config.schema.json` (none yet). Override with `ACCEL__C09__<KEY>`.
- Provider: `default` (`src/accel_c09`). It is the only provider.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c09/ports.py` | `AuditTrail` protocol (an `AuditSink` plus `records`) |
| `src/accel_c09/__init__.py` | append-only store, `create`, `health` |
| `fixtures/c09-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (offline) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
