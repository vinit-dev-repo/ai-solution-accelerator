# A02

Prompt registry (`prompts.registry`). Stub: loads versioned `*.md` prompt files from one directory; the version comes from YAML front matter, and `hash` is the SHA-256 of the prompt text. A missing prompt is `failed` with not found. The full module adds typed template variables, rendering for each provider, environment promotion, diff and rollback, and approval and regression hooks.

**Status:** stub behind the real interface, version 0.1.0. It reads and hashes prompt files;
the rest of the full module is not built.

## What it does, in plain words

The assistant's instructions to the language model are kept as prompt files, not inside the
code. A prompt file has a name and a version at the top, and the text the model will see below.
This module finds the prompt a caller asks for and returns its text with a fingerprint.

Three promises hold:

1. **A prompt is named, not guessed.** The name and version come from the file's front matter,
   never from the file name, so a file can be renamed without changing what it holds.
2. **Every answer can be traced.** The hash is the SHA-256 of the exact text, so a caller can
   record which wording produced an answer.
3. **Nothing outside the folder is read.** A prompt name never becomes a path, so it cannot reach
   another file.

## How it fits

![A02 overview: the caller, the settings that pick the folder, the registry, the prompt files and the declared but unused port|700](docs/a02-overview.svg)

K04 Retrieval asks for a prompt by name (1). The solution settings say which folder to read,
through `package` and `subdirectory`. The registry reads the `*.md` files in that folder (2) and
returns the chosen prompt. The `persistence.sql` port in `module.yaml` is declared but the stub
never calls it, so it is drawn faded.

## `get`, step by step

![UML sequence of one successful A02 prompt lookup](docs/a02-get-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `registry.py` runs them. The
registry reads every prompt file in the folder on each call; it keeps no cache.

## Try it on its own

`examples/quickstart.py` writes two versions of a prompt into a temporary folder, reads them
back and removes the folder. It needs no files in the repository, no database and no network.

```sh
uv run --no-sync python packages/a02/examples/quickstart.py
```

```text
success 1.10 dbfbe13b8683
Answer only from the evidence. Cite each claim with its [n] marker.
Answer only from the evidence. Cite it.
resource.not_found
resource.not_found
```

The first line is the highest version (1.10 is newer than 1.9); then the text of 1.10, the text
of 1.9 asked by name, and the two not-found cases.

In a solution, the manifest selects the module and the settings name the folder:

```yaml
  - { id: A02, version: 0.1.0 }   # from solutions/b03/solution.yaml
```

## Result codes

Every `get` returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `validation.invalid_input` | the name or version is not a valid pattern (lower-case name with dots, dashes or underscores; version numbers such as `1` or `1.10`) |
| `resource.not_found` | no file holds that name, or none holds the version asked for |
| `resource.conflict` | two files declare the same name and version |

Settings errors are raised when the registry is built, not returned: `validation.invalid_input`
for a bad `package`, `subdirectory` or `directory`, and `dependency.unavailable` when the
`package` named in the settings is not installed.

- Provides `prompts.registry` 0.1.0; requires `contracts.core`, `config.composition` and `persistence.sql` (see `module.yaml`); the stub reads files and does not use `persistence.sql`.
- Settings: `config.schema.json` (`package` and `subdirectory`, or the older `directory`). Prefer `package`: the path is resolved against the installed package, so no absolute path is configured. Override with `ACCEL__A02__<KEY>`.
- Providers: `default` (`src/accel_a02`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_a02/` | the registry |
| `fixtures/a02-02/cases/` | sample prompt files (`*.md`) |
| `fixtures/a02-02/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
uv run --no-sync pytest -q
```
