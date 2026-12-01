# E02 - Test kit (accel-testkit)

Shared test infrastructure for the accelerator modules: a pytest plugin that enforces the test
tiers, blocks network access in the offline tiers and fixes the random seed; fixture packs;
seeded synthetic datasets with provenance and a real-data scanner; a compatibility check against
a published contract baseline; and a machine-readable test report with quality gates.

Module: `E02`, version `0.1.0`, wave 1 part ("E02a"). Backlog: `tasks.yaml`.

**Status:** built for the offline tiers (unit, contract, security) at version 0.1.0. The three parts
that need real services (mock provider server, disposable database and queues, end-to-end harness)
are deferred to E02b and are not built.

## What it does, in plain words

Every module in the kit has tests, and each one needs the same rules: keep the slow tests apart from
the fast ones, never let a test quietly reach the internet, and produce a report that says what was
checked. E02 is the shared set of those rules. A module opts in with one line, and then a test run
does four things for every test:

1. **Tests live in the right tier.** The folder (`tests/unit/`, `tests/contract/`, and so on) or a
   marker says which tier a test belongs to. The fast offline tiers run by default.
2. **Offline tests cannot use the network.** A connect or a name lookup fails with an error, so a
   test cannot pass by accident because a server answered.
3. **Runs repeat.** The random generator is seeded before each test, so a random test gives the same
   result on every run.
4. **Every run leaves a report.** The report lists the tiers, the outcome of each test, the backlog
   tasks it covers and the quality gates. A summary command can fail the build on a failed gate or a
   regression against an earlier report.

## How it fits

![E02 overview: the modules' tests and the developer or CI that run them, the plugin, the conformance kit it calls, the report it writes and the summary that reads it|700](docs/e02-overview.svg)

A module's tests, or a developer or CI, start pytest with the plugin. The numbers follow one run: the
plugin runs the C01 conformance checks (1 and 2), reads the gate settings from the module's files (3),
writes the report (4), and the summary command reads that report (5).

## One offline test, step by step

![UML sequence of one offline test in a pytest run|700](docs/e02-test-run-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order the plugin runs them. A test that
tries to open a connection gets `NetworkBlockedError`, which is a plain error and not an `OSError`, so
code under test that retries on connection errors cannot hide it. The plugin then computes the gates
and writes the report.

## Try it on its own

`examples/quickstart.py` builds a tiny module in a temporary folder: one unit test that passes and one
that tries to open a network connection. It runs that module's tests with the plugin and reads the
report. It needs no network.

```sh
uv run --no-sync python packages/e02/examples/quickstart.py
```

```text
pytest exit status: 1 (1 means a test failed, as intended)
tiers run: unit, contract, security
passed   unit      test_addition
failed   unit      test_reaches_the_network
gates: no_failed_tests=fail
```

The failure is the point: the offline tier blocked the connection. In a real module, the same
plugin is loaded by the one line in its `conftest.py` (see Adopting the kit below).

## Result codes

The plugin reports problems with its own settings as pytest usage errors (exit status 4 in pytest).

| Problem | When |
|---|---|
| `--tier` names an unknown tier | a name that is not `unit`, `contract`, `integration`, `security` or `e2e` (or `all`) |
| `--seed` is negative | the seed must be zero or more |
| an untiered test | a test outside `tests/<tier>/` with no tier marker, unless `--allow-untiered` is given |
| two tier markers | one test carries two of them |
| a task marker problem | `task` with no id, or an id that is not like `C02-03` |
| `--require-task-marker` | a selected contract test has no task marker |

The CLI commands (`report summarize`, `synth`, `compat`) exit with 0 for ok, 1 for a failed check and
2 for a usage or file error.

## What the kit provides


| Task | Provided by | Status |
| --- | --- | --- |
| E02-01 Test pyramid and naming rules | `accel_testkit.plugin`, `tiers.py`, `network.py` | built |
| E02-02 Mock provider server and sample payloads | - | deferred to E02b (wave 3+, waits for C08) |
| E02-03 Disposable database, queue and storage | - | deferred to E02b (wave 3+, waits for C06) |
| E02-04 Synthetic client datasets | `synth.py`, `scanner.py`, `safe_values.py` | built |
| E02-05 Contract compatibility checks | `baseline.py` (uses `accel_contract_tools.compat`) | built |
| E02-06 Coverage and regression reports | `report.py`, `cli.py` | built |
| E02-07 End-to-end scenario harness | - | deferred to E02b (wave 3+, waits for C02 and E04-01) |

`accel_testkit.e02b` describes the shape the deferred parts will take. It is not implemented.

## Adopting the kit in a module

1. **Opt in.** Installing the package does not load the plugin, so other modules' suites are not
   affected. In the module's root `conftest.py`:

   ```python
   pytest_plugins = ["accel_testkit.plugin"]
   ```

   (`python -m pytest -p accel_testkit.plugin` does the same for one run.)

2. **Lay out the tests by tier.** Every test belongs to one tier:

   ```
   tests/unit/          pure logic, temporary files only, no network
   tests/contract/      schemas, fixtures and port contracts, no network
   tests/security/      negative and abuse cases, no network
   tests/integration/   real or disposable dependencies; not run by default
   tests/e2e/           a composed solution end to end; not run by default
   ```

   A test file outside `tests/<tier>/` fails the run with a usage error, unless it carries a tier
   marker (`@pytest.mark.unit`, `contract`, `integration`, `security` or `e2e`) or the run
   passes `--allow-untiered`. If a file has both a
   directory tier and a marker, the marker wins. Two tier markers on one test are an error.

3. **Name the backlog task each test verifies** with `@pytest.mark.task("X00-00")` (a module
   id, a dash and two digits, as in `tasks.yaml`). Put a module-level `pytestmark` in a file that
   covers one task. Set `addopts = "--require-task-marker"` under `[tool.pytest.ini_options]`
   to make every contract test name its task; E02 does this.

4. **Keep the three configuration files next to `module.yaml`:**
   - `quality-gates.yaml` - thresholds (`min_tests` per tier, `no_skipped`, `task_coverage`,
     `conformance`, `compat`). Schema: `src/accel_testkit/schemas/quality-gates.schema.json`.
   - `tasks.yaml` - the backlog. A task with `status: deferred` is not required to have a test.
   - `fixtures/<task-id>/valid|invalid/*.json` for contract fixtures in the C01 format, and any
     other free-form case files under `fixtures/<task-id>/cases/`.

5. **Use the helpers** where they fit:
   - `ContractSuite.for_path(__file__)`: runs the C01 conformance kit; one pytest item per check
     (`suite.params()`), or one assertion (`suite.as_test()`). E02 does this in
     `tests/contract/test_conformance.py`.
   - `FixturePack.for_path(__file__)`: reads a module's fixtures.
   - `generate_dataset(out, seed=..., generated_at=...)`, `scan_dataset(path)`: synthetic data and
     the real-data scanner. The scanner refuses e-mail addresses outside the reserved domains,
     telephone numbers outside the fictional ranges, card and IBAN numbers that pass their checksums
     (except published test values), literal secrets and provenance mismatches.
   - `check_against_baseline(baseline, current)`, `assert_compatible(...)`, `find_baseline(root)`:
     compare schemas with the highest published release under `<root>/<major>/<version>/`.
   - `seed` fixture: the run's seed, for anything that needs randomness.

## Tier rules enforced by the plugin

- `unit`, `contract` and `security` are the offline tiers and the default selection
  (`--tier` overrides it; `--tier all` runs everything; `--tier unit,contract` and similar lists
  work).
- Offline tests cannot open sockets or resolve host names. Calls fail with `NetworkBlockedError`,
  which is not an `OSError`, so retry code cannot swallow it. An offline test that truly needs the
  network must carry `@pytest.mark.allow_network`; the right fix is usually a fake, or moving the
  test to `tests/integration/`.
- Before each test the plugin seeds `random` with `--seed` (default 1729) and restores the
  surrounding state afterwards.
- `--require-task-marker` fails the run if a contract test has no `task` marker.
- `--enforce-gates` turns a failed quality gate into exit status 1.

## Running the kit's own tests

From `packages/e02`, using the workspace environment (the repository root's `.venv`):

```sh
uv run pytest                 # the offline tiers (unit, contract, security); 126 tests at 0.1.0
uv run pytest --tier all      # every tier that has tests
```

Do not run `uv sync` just to run tests; the workspace environment is already installed.

## Reports

Each pytest run writes `.testkit/test-report.json` in the pytest rootdir (for example
`packages/e02/.testkit/test-report.json`). It holds tier counts, the tests and their outcomes,
the task map, conformance and compatibility results, optional line coverage, and the gate results.
The `.testkit/` folder is git-ignored in `packages/e02/` and in `contracts/`. Options:
`--testkit-report PATH`, `--no-testkit-report`.

Summaries, which can fail the build:

```sh
python -m accel_testkit report summarize packages/e02/.testkit/test-report.json
python -m accel_testkit report summarize current.json --previous earlier.json   # regressions
python -m accel_testkit report summarize report.json --format markdown --strict
```

Other commands:

```sh
python -m accel_testkit synth generate --out DIR --seed 42 --generated-at 2030-01-01T00:00:00.000Z --rows 5
python -m accel_testkit synth scan DIR...
python -m accel_testkit compat --published contracts/published [--allow-missing-baseline]
python -m accel_testkit compat --baseline DIR --current DIR
python -m accel_contract_tools conformance <module-dir>   # the C01 kit, from contracts/tools
```

Exit codes: 0 ok, 1 a check failed, 2 usage or file error.

## Layout

```
module.yaml, quality-gates.yaml, tasks.yaml, config.schema.json
src/accel_testkit/   the package (plugin.py, tiers.py, network.py, report.py, synth.py,
                     scanner.py, safe_values.py, baseline.py, contract_suite.py, fixtures.py, cli.py,
                     e02b.py for the deferred parts, schemas/)
fixtures/e02-01/     contract fixtures for the module-manifest schema
fixtures/e02-04/cases/sample-dataset/   a generated dataset, with provenance
fixtures/e02-05/cases/  published baseline versions and candidate schema changes
fixtures/e02-06/cases/  previous and current TestReport documents
tests/unit, tests/contract, tests/security
```

`docs/` holds the pictures in this README, and `docs/src/` holds their sources; this README is the
only written documentation so far.

## Known gaps

- E02-02, E02-03 and E02-07 are not built (see the table above).
- The package and its `accel-testkit` script exist only in the workspace environment. Installing
  the package does not load the plugin, so a module that adopts it must add the
  `pytest_plugins` line (step 1). Metadata from before this change still lists the old
  `pytest11` entry point until the environment is next synced with `uv sync`.
