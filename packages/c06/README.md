# C06: persistence and migrations

Project-scoped JSON repositories with optimistic versions, units of work, and a migration runner
that records each module's applied versions. Used by C09, A05, K03 and others through the
`persistence.sql` port.

**Status:** built, version 0.1.0. Both providers pass the same shared checks. The outbox (C06-05)
and backups (E06) are not in this build. The integration tests need a PostgreSQL database and are
skipped without one; that is expected.

## What it does, in plain words

Modules keep records: a document list, an audit trail, a conversation. C06 stores them so that
two projects never see each other's rows, two writers never overwrite each other silently, and a
change to the database layout happens in a known order. It promises three things:

1. **Project boundaries in the key.** Every row is keyed by the caller's project, which comes from its
   context. A request cannot name another project's rows.
2. **No silent overwrite.** An update names the version it read. If someone else changed the row first,
   the write fails with `resource.conflict` and the caller decides what to do.
3. **Known database history.** Migrations run once each, in order, under a lock. A database whose history
   does not match is refused rather than guessed at.

## How it fits

![C06 overview: the modules that store records, the database and its checks, the PostgreSQL and memory providers|700](docs/c06-overview.svg)

The numbers follow one write. A module calls the repository (1). C06 reads its settings (2) and runs its
SQL in one schema (3). The memory provider is the same design in process, used by the offline tests and
demos. The optional secrets port resolves the connection string when it is bound.

## One versioned write, step by step

![UML sequence of one versioned put, from the call to the stored row|700](docs/c06-put-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `postgres.py` runs them. The check
and the write are one statement, so a stale version matches no row and the call returns `resource.conflict`.

## Try it on its own

`examples/quickstart.py` uses the memory provider: no PostgreSQL, no network, no other module.

```sh
uv run --no-sync python packages/c06/examples/quickstart.py
```

```text
migrate: success
insert: success version 1
insert again: resource.conflict
update with version 1: success version 2
update with stale version 1: resource.conflict
other project sees: None
```

In a solution, the module is listed in the manifest. The B03 solutions use the memory provider for
the offline variant and the default PostgreSQL provider for the Postgres variant:

```yaml
  - { id: C06, version: 0.1.0, provider: memory }   # offline variant
  - { id: C06, version: 0.1.0 }                      # Postgres variant
```

## Result codes

| Code | When |
|---|---|
| `resource.conflict` | `put` with `expected_version` 0 or none on a key that exists; `put` with `n >= 1` when the stored version is not `n` or the key is absent |
| `validation.invalid_input` | a bad key or collection name, a value that is not a JSON object or is too large, `limit` outside 1 to 1000, a migration that fails |
| `auth.unauthenticated` | the context is not valid |
| `dependency.unavailable` | the connection pool cannot give a connection in time, or cannot be opened |
| `outcome.uncertain` | a commit whose outcome is unknown; the result carries a `reconciliation_ref` and must be checked, not retried blindly |
| `internal.error` | any other failure; only the exception class name is reported |

- Provides `persistence.sql` 0.1.0; requires `config.composition` and `contracts.core` (see `module.yaml`).
  `secrets.store` is optional: the DSN is a `secret://` reference resolved through it.
- Providers: `default` (`src/accel_c06/postgres.py`, PostgreSQL through psycopg 3 with a bounded
  pool) and `memory` (`src/accel_c06/memory.py`, in process, same behaviour).
- Port: `src/accel_c06/ports.py` (`Database`, `Repository`, `UnitOfWork`, `Migration`, `Record`, `Page`).
- Settings: `config.schema.json`. Override with `ACCEL__C06__<KEY>`.

## Behaviour

| Operation | Rule |
|---|---|
| Row identity | `(module_id, collection, project_id, key)`. The project always comes from the `ExecutionContext`. |
| `put(..., expected_version=None or 0)` | Insert. An existing key in the project is `resource.conflict`. |
| `put(..., expected_version=n)`, `n >= 1` | Update only if the stored version is `n`; the version becomes `n + 1`. Otherwise `resource.conflict`. Absent key is also a conflict. |
| `get` / `delete` | Absent key: `get` returns `None`, `delete` returns `False`. |
| `list(prefix, limit, cursor)` | Keyset pagination in key order (C collation, equal to UTF-8 byte order). `limit` 1 to 1000. `next_cursor` is an opaque string; a write between pages never repeats or skips a key. |
| Values | JSON objects only, no NaN or Infinity, at most `max_value_bytes` (default 1 MiB). |
| Keys and names | Keys 1 to 512 characters without control characters. Collections `^[a-z][a-z0-9_]{0,62}$`. Module ids are C01 module identifiers. |

Every result is a C01 `Result`. Outcomes: `success`, `failed` (with a taxonomy code), and `uncertain`
(a commit whose outcome is unknown; it carries a `reconciliation_ref` and is never retried blindly).

## Transactions and raw access

- A repository call outside a unit of work is one transaction: committed on success, rolled back on
  any error.
- `db.unit_of_work()` yields one transaction. Repository writes made through `uow.repository(...)`
  and statements run on `uow.raw()` commit together or not at all. A failed result from any
  operation inside the block fails the whole unit: it is rolled back and `ContractError` with that
  code is raised when the block ends.
- `db.raw()` (default provider) returns the bounded `ConnectionPool`. A statement run through it is a
  **separate** transaction from repositories. Use `uow.raw()` to share a transaction.
- Connections have `search_path` set to the configured schema, then `public` (pgvector lives there).
- The memory provider has no connection: `raw()` and `uow.raw()` return `None`. A module that needs a connection must use the `default` provider.
- Module-owned tables are named `<lower-case module id>_<name>` (`table_name()` in `common.py`), for
  example `k03_chunks`, and are created only in that module's own migrations.

## Migrations

`db.migrate(module_id, migrations)` takes migrations numbered 1..n. It:

1. takes a transaction-scoped advisory lock per schema, so concurrent starts serialise;
2. creates `<schema>.c06_schema_migrations` if needed and reads the module's applied versions;
3. refuses a database whose applied versions are unknown, gapped, or whose SQL checksum has changed;
4. runs the pending migrations in one transaction, with `search_path` set to the schema, and records each.

A failing migration rolls back everything it applied for that call and returns `validation.invalid_input`
with the exception class in `cause_code`. Re-running is a no-op. A fresh install and an upgraded install
produce the same tables, columns, indexes and migration record (integration test).

C06's own migrations (`src/accel_c06/migrations.py`) create `c06_records`. `create()` applies them.

## Configuration

| Key | Default | Meaning |
|---|---|---|
| `dsn` | `secret://persistence/dsn` | Secret reference to the connection string; resolved through `secrets.store`. |
| `schema` | `accel` | Schema for C06 tables and the migration record. |
| `pool_min` / `pool_max` | 1 / 10 | Pool bounds (`pool_max` at most 100). |
| `pool_timeout_s` | 5 | Wait for a free connection before `dependency.unavailable` (retryable). |
| `connect_timeout_s` | 10 | Connection attempt timeout. |
| `max_value_bytes` | 1048576 | Largest accepted value. |

No literal DSN is accepted. A missing `secrets.store` port fails closed. Connection and driver text is
not copied into results; only the exception class name goes into `cause_code`.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest with the `default` and `memory` providers |
| `config.schema.json` | settings of this module |
| `src/accel_c06/` | `ports.py`, `common.py` (shared rules), `postgres.py`, `memory.py`, `migrations.py`, `settings.py` |
| `fixtures/c06-0x/{valid,invalid}/` | C01-format result fixtures per task |
| `tests/support/` | shared behaviour checks run on both providers (`c06_checks.py`) and helpers |
| `tests/contract/` | memory provider against the shared checks, task-marked |
| `tests/unit/`, `tests/security/` | pure rules, settings, DSN handling, hostile input |
| `tests/integration/` | PostgreSQL: the same checks plus pool, transaction-sharing, migration equivalence, concurrency |

## Running the tests

Offline tiers (default; no database needed):

```sh
uv run --no-sync pytest -q
```

Integration tier (PostgreSQL). Set the database URL in the environment, never in a file. Each test creates
and drops its own uniquely named schema. Without the variable the tests are skipped:

```sh
ACCEL_TEST_DATABASE_URL='postgresql://<user>:<password>@127.0.0.1:55432/accel' uv run --no-sync pytest -q --tier integration
```

Conformance (from the repository root):

```sh
uv run --no-sync python -m accel_contract_tools conformance packages/c06
```

## Known limits

- Row-level security is not used; isolation is by key construction and the tests above.
- A module's raw SQL can reach any table in the schema; the table-prefix rule is a convention, not an enforced grant.
- `expected_version` applies to `put` only; `delete` has no version check.
- The outbox (C06-05) and backup (E06) are not in this build.
