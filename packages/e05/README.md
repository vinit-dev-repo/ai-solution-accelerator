# E05

DevSecOps governance (`governance.devsecops`). Stub: three checks that run offline. `scan_secrets` looks for literal credential shapes in files (values are masked to their first four characters). `scan_dependencies` reads the workspace `uv.lock`, flags packages with no pinned version and packages installed from git or URL sources. `check_synthetic` reuses the real-data scanner from `accel_testkit` (e-mail domains, telephone ranges, card and IBAN checksums). The full module adds dependency and container vulnerability scans, licence review against an allow-list (uv.lock records no licences, so the full module reads installed metadata), SBOM presence checks, static and dynamic security tests, and the threat-model and incident procedures.

- Provides `governance.devsecops` 0.1.0; requires `contracts.core` and `build.pipeline` (see `module.yaml`). The stub does not call `build.pipeline`.
- Checks return a C01 Result; findings are data inside a successful `ScanReport`. A missing path or `uv.lock` is `failed` with not found.
- Settings: `config.schema.json` (`max_file_bytes`). Override with `ACCEL__E05__<KEY>`.
- Providers: `default` (`src/accel_e05`).

**Status:** stub behind the real interface, version 0.1.0. The three checks run offline; the full
vulnerability scans, licence review, SBOM checks and threat-model procedures are not built yet.

## What it does, in plain words

Before a kit module ships, someone should look for the mistakes that are easy to make and hard to
see: a password pasted into a source file, a package with no pinned version, a package pulled from a
random git address, test data that looks like a real person's e-mail or card number. E05 runs those
three looks and reports what it found. It does not fix anything and it does not decide that a build
is bad; it returns a list of findings for a person or a pipeline to act on.

Three promises hold:

1. **Secrets are never printed in full.** A flagged value shows its first four characters and then `***`.
2. **Findings are data, not errors.** A scan that finds problems still succeeds, and its findings are in
   the report. Only a missing path, or a missing `uv.lock`, is a failed call.
3. **Nothing leaves the machine.** The checks read local files and the workspace `uv.lock`; they make
   no network call.

## How it fits

![E05 overview: the callers, the three checks, the two rules they borrow, the files they read and the result they return|700](docs/e05-overview.svg)

A solution lists E05 in its manifest, and a developer or script calls the checks directly. The numbers
follow one scan: the secret scan compares each line with the C01 secret shapes (2), the synthetic-data
check uses the scanner from E02 (3), the files are read (4), and the result comes back (5).

## One secret scan, step by step

![UML sequence of one secret scan in E05|700](docs/e05-secret-scan-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `checks.py` runs them. Each line
of a file is tested against every secret shape, and the first shape that matches is reported. The
dependency scan and the synthetic-data check follow the same pattern, with `uv.lock` or the E02 scanner
in place of the secret shapes.

## Try it on its own

`examples/quickstart.py` builds a throwaway folder with one source file that holds a fake key and a
`uv.lock` with one unpinned package and one git package. It runs the two scans and asks for a path
that does not exist. It needs no network.

```sh
uv run --no-sync python packages/e05/examples/quickstart.py
```

```text
scan_secrets: success ok = False files scanned = 1
  literal_secret - value looks like a literal secret (API key with sk- prefix): sk-a***
scan_dependencies: success ok = False packages = 3
  missing_version - package unpinned-lib has no pinned version
  external_source - package git-lib is installed from a git source; review its licence and provenance
missing path: failed resource.not_found
```

In a solution, E05 is selected by the manifest, and its one setting (`max_file_bytes`) comes from the
configuration:

```yaml
modules:
  - { id: E05, version: 0.1.0 }
```

## Result codes

Every check returns a C01 Result. Findings sit inside a `success` Result.

| Code | When |
|---|---|
| `resource.not_found` | a path to scan does not exist (`scan_secrets`, `check_synthetic`), or `uv.lock` is not at the workspace root (`scan_dependencies`) |
| `validation.invalid_input` | `uv.lock` cannot be parsed as TOML or is not valid UTF-8 |

Finding rules inside a successful Result: `literal_secret` (a line matches a secret shape),
`file_too_large` (a file over `max_file_bytes` is listed and not read, by `scan_secrets` and `check_synthetic`),
`missing_version` and `external_source` (in `uv.lock`), and the rules of the E02 scanner
(`check_synthetic`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_e05/ports.py` | `Governance`, `ScanReport`, `ScanFinding` |
| `src/accel_e05/checks.py` | the three checks |
| `fixtures/e05-02/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
uv run --no-sync pytest -q
```
