# C07: storage.objects (stub)

Stores immutable objects on the local filesystem under `<root>/<project_id>/`, named by SHA-256,
so identical bytes give the same `ArtifactRef`. Reading or deleting another project's ref is
denied with `auth.forbidden`. Only a size limit (`max_bytes`) is enforced; there is no type or
malware check.

**Status:** stub behind the real interface (`storage.objects` 0.1.0), version 0.1.0. It is a
local folder store: no S3, no signed URLs, no malware scan, no versions.

The full module adds S3-compatible storage, signed URLs with expiry and scope, file type,
size and malware-scan hooks, lifecycle and versioning, and streaming transfer (C07-01 to C07-06).

## What it does, in plain words

The assistant keeps the original files it is given, such as an uploaded handbook, so the
text can be read again later. C07 is the place those files go. Each file is stored once,
under a fingerprint of its bytes (its SHA-256, a long code that changes if even one byte
changes). The caller gets back a small reference, an `ArtifactRef`, and keeps that instead
of the file.

Three promises hold:

1. **A project never reads another project's files.** A reference from another project is
   refused with `auth.forbidden`, before any file is opened.
2. **Same bytes, same reference.** Storing identical bytes twice gives the same reference
   and writes nothing new. Stored files never change.
3. **Size is capped.** Anything over `max_bytes` (5 MB by default) is refused before it is
   written.

## How it fits

![C07 overview: K01 Ingestion calls the store, which checks the request and writes to a folder per project; two declared ports are not called yet|700](docs/c07-overview.svg)

K01 Ingestion is the only module that calls `storage.objects`. It calls `put` when a document
is stored, and `delete` when a document or one of its versions is removed. The store runs its
checks, then writes the bytes to a folder named for the project. The dashed box lists two ports that C07 declares but this stub
does not call yet.

## One put, step by step

![UML sequence of one successful put in C07|700](docs/c07-put-sequence.svg)

Solid arrows are calls and the dashed arrow is the reply, in the order `LocalObjectStore.put`
runs them. If any check fails, the call returns `failed` at once and nothing is written.

## Try it on its own

`examples/quickstart.py` runs C07 alone in a temporary folder. It needs no database and no
network, and the stub calls none of its ports, so there are no stand-ins.

```sh
uv run --no-sync python packages/c07/examples/quickstart.py
```

```text
put: success sha256:feaedf317028...
same bytes, same ref: True
get: success Refunds are paid within thirty days.
other project: auth.forbidden
delete: True
after delete: resource.not_found
```

The module is chosen in a solution manifest. The real line from `solutions/b03/solution.yaml`:

```yaml
modules:
  - { id: C07, version: 0.1.0 }
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `auth.forbidden` | `get` or `delete` with a ref whose project is not the caller's project |
| `validation.invalid_input` | `project_id` is not a safe folder name, the name is not a plain file name, the content type is not a media type, `data` is not bytes, the bytes are over `max_bytes`, or the ref is malformed or its `artifact_id` does not match its hash |
| `resource.not_found` | `get` of a ref with no stored object in this project |
| `internal.error` | the stored bytes do not match their hash when read |

`delete` of an object that is not there is not an error: it returns success with `false`.

## Provides and settings

- Provides `storage.objects` 0.1.0. Requires `authz.policy`, `secrets.store`, `config.composition` and `contracts.core` as declared in `module.yaml`; the stub uses none of the first two yet.
- Settings: `config.schema.json` (`root`, `max_bytes`). Override with `ACCEL__C07__<KEY>`.
- Provider: `default` (`src/accel_c07`). It is the only provider.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c07/ports.py` | `ObjectStore` protocol |
| `src/accel_c07/__init__.py` | local store, `create`, `health` |
| `fixtures/c07-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (offline) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
