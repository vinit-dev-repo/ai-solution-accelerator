# K01 - Document ingestion and parsing

Accepts an upload, parses it, stores the source and the parsed sections, and tells the
listeners when a version becomes ready or is retired. Provides `knowledge.ingest` 0.1.0 (see
`src/accel_k01/ports.py`); requires `authz.policy`, `contracts.core`, `jobs.queue` and
`storage.objects`; `persistence.sql` and `audit.sink` are optional (see Deviations).

**Status:** built at a minimal level for the B03 walking skeleton, version 0.1.0. Plain text,
Markdown and HTML only; no PDF or DOCX, no quarantine sandbox and no parser timeouts yet.

## What it does, in plain words

Before an assistant can answer from a company document, the document has to be taken in:
uploaded, checked, read and kept. K01 does that. It keeps the original bytes, cuts the text into
numbered sections, and remembers each version. When a document changes, it tells the search index
(through a listener) to drop the old version and add the new one. When a document is deleted, the
index is told to remove it.

Three promises hold for every backend:

1. **Nothing is taken in without a check.** Every write asks the policy port for permission and
   fails closed when the policy check fails.
2. **The same bytes are never stored twice.** The hash is SHA-256 of the uploaded bytes, so an
   unchanged re-upload is reported as `duplicate` and changes nothing.
3. **Section numbers are stable.** A locator depends only on the document's structure, so adding
   text at the end does not renumber the sections before it, and a citation stays valid.

## How it fits

![K01 overview: the callers, the checks the service runs, the policy, storage, job queue and SQL ports, and the listener|700](docs/k01-overview.svg)

The numbers follow one upload. B03 Assistant passes the upload in (1). K01 asks the policy port
for permission (2), stores the source bytes (3), and queues the ready or deleted notice through the
job queue (4), which calls the listeners such as the B03 indexer (5). The parsed versions and the
document records live in a SQL table (`persistence.sql`).

## One upload, step by step

![UML sequence of one new upload to K01](docs/k01-ingest-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `documents.ingest` runs them.
A failed check at any step returns a `failed` Result at once and nothing below it runs. A duplicate
stops at step 5, before anything is written. Listeners are not called from `ingest`: K01 queues
`k01.document.ready` through C08, which runs the listeners at once.

## Try it on its own

`examples/quickstart.py` runs K01 alone, with small stand-ins for its four ports (policy, object
store, job queue and SQL repository). It needs no database and no network.

```sh
uv run --no-sync python packages/k01/examples/quickstart.py
```

```text
first upload
  listener: ready handbook v1
  {'status': 'success', 'trace_id': 'trace-1', 'data': {'document_id': 'handbook', 'version': 1, 'content_hash': 'sha256:1b92e160bd3afbafff28084200506636b9faca9d32e99ff707ccf94ea9a2df50', 'state': 'ready'}}
same bytes again
  duplicate
changed text
  listener: deleted handbook version=1
  listener: ready handbook v2
  2
parsed sections
  [{'locator': 'p1', 'heading': '', 'text': 'Refunds take 14 days.'}]
delete
  listener: deleted handbook version=None
  deleted
caller without the write scope
  auth.forbidden
```

In a solution, K01 is not constructed by hand. The solution manifest selects it and C02 binds its
ports. The line from `solutions/b03/solution.yaml`:

```yaml
  - { id: K01, version: 0.1.0 }
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `auth.forbidden` | the context lacks `knowledge:write` (ingest, delete) or `knowledge:read` (status, parsed); or the policy port does not allow `document.ingest` / `document.delete` |
| `validation.invalid_input` | a bad `document_id`, data that is not bytes, larger than `max_upload_bytes`, an unsupported content type, no filename, a title over 200 characters, text that is not UTF-8 or has NUL characters, a document that cannot be parsed or has no text |
| `policy.blocked` | the policy port raised an error; the check fails closed |
| `resource.not_found` | status, parsed or delete for a document that does not exist or is deleted |
| `resource.conflict` | a write lost a race: the SQL repository reports a changed version (passed through from C06) |
| `dependency.unavailable` | `persistence.sql` is not bound (every operation); or `authz.policy`, `storage.objects` or `jobs.queue` is missing when the module is created |
| `outcome.uncertain` | the change is saved but a listener failed; the result carries `reconciliation_ref` (`reconcile:<document_id>:v<version>`) and the caller must reconcile before retrying |
| `internal.error` | a listener raised; only the exception type is reported, never a message |

Storage and job-queue failures are passed through with their own codes.

## Behaviour

- **Formats**: `text/plain`, `text/markdown`, `text/html`. Anything else is `validation.invalid_input`.
  PDF and DOCX are deferred (K01-02 in the manual).
- **Limits**: `max_upload_bytes` (default 5 MB) is checked before parsing; NUL characters and
  non-UTF-8 content are refused.
- **Duplicates**: the content hash is SHA-256 of the uploaded bytes. The same `document_id` with
  the same hash, while the current version is `ready`, returns state `duplicate` and changes nothing.
  A document that was deleted and is uploaded again gets a new version.
- **Version replacement**: a new hash creates the next version. The old version's listeners get
  `on_deleted` before the new version's `on_ready`.
- **Delete**: tombstones the document first (state `deleted`, `tombstoned_at`, no source), then
  removes the stored source from C07 and the parsed version, then calls `on_deleted(version=None)`
  before returning. Deleting again is idempotent. If the tombstone cannot be saved, nothing has been
  removed and the document is unchanged (`ready`). If the source cannot be removed after the
  tombstone, the document stays deleted and the result is `uncertain` with the reason. The file is
  listed on the record (`pending_source_removals`) and the removal is tried again on the next delete
  or upload of that document, until C07 confirms it is gone. A second delete then returns `success`.
  The record never goes back to `ready` for a missing source. The same holds for the listener
  notice: the tombstone carries `pending_deleted_notice` until every listener has confirmed, a
  repeated delete sends the notice again, and it returns `success` only when no file and no notice
  is owed. An upload after a missed notice sends it before announcing the new version. The notice
  goes to all listeners again, so `on_deleted` must be safe to repeat. There is no background
  retry yet: that needs a job queue with retries, and C08 is a stub. Until someone deletes or
  uploads the document again, a listener that missed the notice still holds the old content.
- **Locators** (`parsing.py`): text paragraphs are `p<n>`; in Markdown and HTML, text before the
  first heading is `p<n>`, level-1 headings are `s<a>` and deeper headings `s<a>.<b>`. Locators
  depend only on structure, so appending content does not renumber earlier sections.
- **Listeners** are called synchronously through the C08 job queue (`k01.document.ready`,
  `k01.document.deleted`). When a listener fails, the result is `uncertain` with a
  `reconciliation_ref` (`reconcile:<document_id>:v<version>`): the state change is committed,
  and the caller must reconcile the listener before retrying.
- **Scopes**: `knowledge:write` for ingest and delete, `knowledge:read` for status and parsed.
  Each write also asks `authz.policy` (`document.ingest` / `document.delete`) and fails closed.

## Settings

`config.schema.json`: `max_upload_bytes` (integer, 1 to 52428800, default 5242880).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest (provider `default`) |
| `src/accel_k01/` | `__init__.py` (Documents, create, health), `ports.py`, `parsing.py`, `results.py` |
| `fixtures/k01-01`, `fixtures/k01-08` | C01 result fixtures, `valid/` and `invalid/` |
| `tests/contract`, `tests/security`, `tests/unit` | suites; contract tests carry `task` markers |
| `docs/` | the two pictures and their sources in `docs/src/` |
| `examples/quickstart.py` | the module running alone |

## Run the tests

```sh
uv run --no-sync pytest -q     # from packages/k01
uv run --no-sync python -m accel_contract_tools conformance packages/k01   # from the repo root
```

## Deviations from DESIGN.md

- **State**: DESIGN.md says state lives in a C06 repository, but the manual's `requires` for K01
  does not list `persistence.sql` and the `requires` list must not change. It is declared under
  `optional_requires` and bound by the solution. Without it, every operation returns
  `dependency.unavailable` and `health` reports `degraded`.
- **Policy check**: K01 asks `authz.policy` again on write, for defence in depth. It reads the
  decision from `data.allowed` of the `authorize` result; this is an assumption about C04's shape.
- Only the three formats above; no quarantine sandbox or parser timeouts yet.
