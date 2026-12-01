# K03 - Vector search

Stores chunk vectors and answers ranked queries for one project. Provides `knowledge.search`
0.1.0 (`Index` and `Search` in `src/accel_k03/ports.py`); requires `authz.policy`,
`contracts.core`, `knowledge.embed` (K02) and `persistence.sql` (C06), see `module.yaml`.

**Status:** built at a minimal level for the B03 walking skeleton, version 0.1.0. Exact search
only; no approximate (ANN) index yet.

## What it does, in plain words

An assistant that answers from company documents first has to find the few passages that
relate to the question. K03 is the part that finds them. Documents are cut into chunks and
each chunk is stored with a vector, a list of numbers that stands for its meaning. A question
is turned into a vector the same way, and K03 returns the chunks whose vectors are closest,
best first, each with a reference to its source so the answer can cite it.

Three promises hold for every backend:

1. **A project never sees another project's documents.** The project filter runs before
   ranking, in the same step, and a missing filter stops the query.
2. **One embedding model per index.** Mixing vectors from two models gives meaningless
   scores, so K03 refuses and asks for a rebuild.
3. **The same behaviour in memory and in PostgreSQL.** Both providers pass one shared set
   of contract checks, so a solution can be developed offline and deployed on a database.

## How it fits

![K03 overview: callers, the shared index service, the two ports it requires and the two providers|700](docs/k03-overview.svg)

The numbers follow one query. K04 calls `query` (1); the service takes the project filter from
the policy port (2), has the text embedded (3), and runs one ranked search in the provider the
solution chose (4), which for the default provider is one SQL statement (5).

## One query, step by step

![UML sequence of one successful K03 query|700](docs/k03-query-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `core.py` runs them. A
failed check at any step returns a `failed` Result at once and nothing below it runs.

## Try it on its own

`examples/quickstart.py` runs K03 alone, with the memory provider and a small stand-in for
each of its two ports. It needs no database and no network.

```sh
uv run --no-sync python packages/k03/examples/quickstart.py
```

```text
success
0.612  handbook p1  refunds are paid within thirty days
0.204  handbook p2  parking permits are issued by reception
auth.forbidden
```

The example also indexes a matching chunk for a second project; it does not appear in the
first project's results. The last line is a caller without the `knowledge:read` scope.

In a solution, K03 is not constructed by hand. The solution manifest selects it and C02 binds
its ports:

```yaml
modules:
  - { id: K03, version: 0.1.0 }                      # default provider: pgvector
  # - { id: K03, version: 0.1.0, provider: memory }  # offline variant
```

The settings (see Settings below) come from the solution's configuration, not from the manifest.

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `auth.forbidden` | the context lacks `knowledge:read` (query) or `knowledge:write` (upsert, delete) |
| `validation.invalid_input` | empty text, `top_k` outside 1 to 100, `min_score` outside -1 to 1, a wrong vector length or dimension, chunks from more than one document version |
| `policy.blocked` | the policy port is missing, fails, or returns a filter for another project |
| `resource.conflict` | the index was built with another embedding model |
| `dependency.unavailable` | `knowledge.embed` is not bound, or the index store cannot be reached |
| `internal.error` | any other backend failure; only the exception type is reported, never a driver message |

## Providers (chosen in the solution manifest)

| Provider | Entrypoint | What it is |
|---|---|---|
| `default` | `accel_k03:create` | pgvector on PostgreSQL through C06 `raw()`; cosine distance |
| `memory` | `accel_k03.memory:create` | exact cosine search in process; offline tiers and the offline demo |

Both pass the same contract checks (`tests/index_contract.py`).

## Behaviour

- **Project filter first.** A query takes `C04.scope_filter(ctx, "document")`. The filter's
  `project_id` must be the context's project; otherwise the query fails with `policy.blocked`
  (fail closed, also when the policy port is missing or returns nothing). In SQL, the filter is in
  the `WHERE` clause of the statement that orders by distance, so it is applied before the top-k
  cut. The memory provider scores only the project's rows before sorting.
- **Dimension and model.** The index has one dimension (`embedding_dimension`, default 256) and
  one embedding model. Every chunk row records the model name, version and dimension. An
  upsert with another dimension, or with a vector whose length differs, is `validation.invalid_input`.
  An upsert or query with another model name or version is `resource.conflict`: switching
  embedding vendor fails loudly; the index must be rebuilt.
- **One live version per document.** An upsert of version N removes the rows of the same
  document's other versions in the same step. `delete(document_id, version)` removes one version;
  `delete(document_id)` removes all of them. Both return the number of rows removed.
- **Query** embeds the text with `knowledge.embed` using `purpose` `query`, then returns hits
  ordered by score (ties by chunk id). Each hit carries the chunk, the score and an
  `EvidenceRef` (document, version, locator, chunk id, title).
- **Scopes**: `knowledge:write` for upsert and delete, `knowledge:read` for query.

## Settings

`config.schema.json`:

- `schema`: PostgreSQL schema for `k03_migrations`, `k03_index` and `k03_chunks` (default
  provider only). Lower-case identifier, default `public`.
- `embedding_dimension`: integer 1 to 16000, default 256. Fixed for the index.

## Storage (default provider)

`k03_migrations` records applied migrations (version 1 creates the other two tables, once).
`k03_index` has one row: dimension, model name and version. `k03_chunks` has primary key
`(project_id, chunk_id)`, the K02 fields, model columns and `embedding vector(<dimension>)`.
Statements run with `SET LOCAL search_path TO <schema>, public`. Exact search only (no ANN index yet).

## Tests

```sh
uv run --no-sync pytest -q                              # offline: contract and unit tiers (memory)
ACCEL_TEST_DATABASE_URL=postgresql://accel:...@127.0.0.1:55432/accel \
  uv run --no-sync pytest -q --tier integration         # pgvector, against a real database
```

Integration tests create and drop a schema with a unique name per test. They are skipped when
`ACCEL_TEST_DATABASE_URL` is unset. `tests/integration/standin.py` is a test-only stand-in for
C06 `raw()`: it returns an open `psycopg_pool.ConnectionPool` on the test DSN.

## Layout

| Path | What it is |
|---|---|
| `module.yaml`, `config.schema.json` | manifest and settings |
| `src/accel_k03/` | `__init__.py` (default create), `core.py` (shared service), `pgvector.py`, `memory.py`, `ports.py`, `results.py` |
| `fixtures/k03-01`, `k03-04`, `k03-06` | C01 result fixtures |
| `tests/index_contract.py` | the shared contract checks |
| `tests/contract`, `tests/integration` | memory and pgvector runs of the same checks |

## Deviations from DESIGN.md

- The chunk model carries `title` (K02's addition); K03 stores it for `EvidenceRef.title`.
- K03 creates its own tables through `raw()` and does not use `Database.migrate`, because
  C06's migration runs in C06's schema while K03 needs its own (and the tests need a unique one).
  K03 records its migration in its own `k03_migrations` table.
- `embedding_dimension` is a configuration value, not something read from the first embedding:
  the vector column is created with it, so a mismatch is caught at write time.
- Policy errors: a missing or unusable filter is reported as `policy.blocked`.
