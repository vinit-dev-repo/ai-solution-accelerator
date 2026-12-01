# C02: configuration and composition

`accel_config` loads a solution's configuration, pins its modules in a lockfile, checks that
the solution can be assembled, and scaffolds new modules and solutions. It is the module
that turns a solution manifest into a running set of module instances.

Module C02 depends on C01 (`contracts.core`). The contract types, error taxonomy and
manifest schema come from `accel_contracts` and `accel_contract_tools`.

**Status:** built, version 0.1.0, and tested offline (195 tests pass). It is the real
assembly runtime, not a stub. The mock modules it ships are for scaffolds and tests only.

## What it does, in plain words

A solution is a list of modules, each one a piece that does one job, such as identity,
audit or search. Before a solution can start, somebody has to check that the list is
complete, that the settings are right and that no piece is missing. C02 does that check and
then starts the pieces in the right order. It promises three things:

1. **Nothing starts until the whole plan is checked.** Every problem is reported at once, so
   a team fixes them in one pass instead of one restart at a time.
2. **The required baseline cannot be switched off.** Some capabilities (identity, authorization,
   audit and others) must have an enabled provider in every solution. Settings can add
   requirements, but no setting or environment variable can remove one.
3. **Secrets stay out of the output.** Credentials are references, not values, and the
   printed configuration and error messages never show secret values.

## How it fits

![C02 overview: callers, the assembly, the files it reads, and what it builds or reports|700](docs/c02-overview.svg)

The numbers follow one assembly. The B03 server calls `assemble` (1). C02 reads the solution
files and the settings (2) and then builds each enabled module (3). The lockfile and the health
report are separate outputs: `lock create` writes the lock, and the caller asks for health.

## Assembling a solution, step by step

![UML sequence of one assemble call, from start-up to the returned Assembly|700](docs/c02-assemble-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `assembly.py` runs them.
Steps 2 and 3 only check, so a problem there stops the call before any module is built. Step 4
is the first point where a module's code runs, and step 5 repeats it for each enabled module.

## Try it on its own

`examples/quickstart.py` scaffolds a small solution in a temporary folder, assembles it, then
adds a configured requirement that nothing provides, to show the baseline rule refusing it. It
needs no database and no network.

```sh
uv run --no-sync python packages/c02/examples/quickstart.py
```

```text
build order: C01, MOCK01, S01
capabilities: audit.sink, authz.policy, contracts.core, governance.devsecops, identity.authn, s01.example, telemetry.core
health: ok
echo provider: MockModule
refused: baseline_missing
   no module of the solution provides baseline capability 'llm.gateway': added by configuration (C02.baseline_capabilities)
```

In a real solution, a person or the start-up code runs the same checks from the command line
or calls `assemble` directly. The B03 solution lists its modules in its manifest, and C02 reads
it. The line for C02 in `solutions/b03/solution.yaml` is:

```yaml
  - { id: C02, version: 0.1.0 }
```

## Result codes

`assemble` and `plan_assembly` raise a `ConfigError` (a `ContractError` with a list of
problems). The problem kinds are below. The command line maps them to exit codes: `0` ok,
`1` a check failed, `2` usage or file error.

| Kind | When |
|---|---|
| `baseline_missing` | a required capability has no provider, or its provider is disabled |
| `module_disabled` | an enabled module needs a capability whose provider is disabled |
| `module_unknown` | a policy names a module that is not part of the solution |
| `provider_unknown` | the solution asks for a provider the module does not declare |
| `capability_unsupported` | the solution asks for a capability flag the chosen provider does not support |
| `entrypoint_invalid` | an entrypoint cannot be imported, or is not callable |
| `manifest_invalid` | a module manifest has a bad `providers` section |
| `config_invalid`, `config_missing`, `section_unknown` | a setting is wrong, missing, or names an unknown section |
| `env_unknown_variable`, `env_type_error` | an `ACCEL__` variable names nothing, or its value has the wrong type |
| `plaintext_credential` | a credential or secret setting holds a literal value instead of a `secret://` reference |
| `lock_drift` | `lock verify` finds the lock does not match the solution or the manifests |
| `internal.error` | a module factory raised; the message names the module and the exception type only |

## Layout

| Path | What it is |
|---|---|
| `src/accel_config/` | the package (config, env, lock, assembly, baseline, scaffold, CLI) |
| `src/accel_config/baseline.py` | the baseline floor, a code constant |
| `config.schema.json` | settings of C02 itself (section `C02`) |
| `policies.schema.json` | typed view of the solution's `policies` object |
| `module.yaml` | C02's own manifest |
| `fixtures/c02-01` … `c02-07` | golden fixtures per task; `cases/` drive the tests |
| `tests/unit`, `tests/contract`, `tests/security` | the test suite |

## CLI

Installed as `accel`; also `python -m accel_config`. Every command accepts `--json`.
Output never contains secret values.

| Command | What it does |
|---|---|
| `config validate SOLUTION -m MODULES [-c FILE]` | resolve and validate the configuration |
| `config show SOLUTION -m MODULES [-c FILE]` | print the resolved configuration, redacted, with the origin of each value |
| `lock create SOLUTION -m MODULES [-o FILE] [--strict]` | resolve the solution and write the lockfile |
| `lock verify LOCK SOLUTION -m MODULES` | fail when the lock has drifted from the solution or manifests |
| `assemble SOLUTION -m MODULES [-c FILE] [--check]` | plan the assembly; without `--check`, instantiate every enabled module and report health |
| `scaffold module ID DIR [--capability CAP]` | write a module skeleton (passes the C01 conformance kit as generated) |
| `scaffold solution ID DIR [--module-id ID]` | write a solution that assembles against mock providers |

`MODULES` is one or more module directories or manifest files, as accepted by the C01 `deps` tool.

Exit codes: `0` ok, `1` a check failed (for example a baseline or drift problem), `2` usage
or file error (unreadable file, bad argument, non-empty scaffold target).

## Configuration precedence

Lowest first:

1. **defaults**: the `default` keywords of each section's JSON Schema;
2. **project file** (`-c`): one top-level key per module id for module sections; the solution
   manifest supplies `policies` and `credentials` (a project file cannot set them);
3. **environment**: `ACCEL__<SECTION>__<KEY>[__<SUBKEY>]`. Segments match schema property
   names case-insensitively, `-` in a property name matches `_`, and the value is typed by the
   schema (booleans, integers, numbers, enums, arrays as JSON or comma lists, objects as JSON).

`config show` reports the layer and source of every value. Unknown variables, wrong types and
unknown sections are errors that name the variable, never its value.

## Secrets

Credentials and any setting marked `x-secret` must be `secret://` references. A literal value
is reported as `plaintext_credential`. C02 recognises references but does not resolve them;
resolution belongs to C05. `EnvSecretResolver` is a development-only fake that refuses to run
in the `production` environment. Redaction covers schema annotations, `secret://` values, key
names such as `password` or `api_key`, and well-known credential shapes.

## Baseline rule

The manual's rule: every solution requires an enabled provider for each capability below, and
`assemble` fails otherwise.

| Module | Capability | Condition |
|---|---|---|
| C01 | `contracts.core` | always |
| C03 | `identity.authn` | always |
| C04 | `authz.policy` | always |
| C09 | `audit.sink` | always |
| E01 | `telemetry.core` | always |
| E05 | `governance.devsecops` | always |
| A07 | `ai.guardrails` | only when an enabled module provides `llm.gateway` (A01) |

**The floor is code.** `FLOOR` in `baseline.py` is a tuple of frozen records. Nothing reads it
from a file or the environment.

**Configuration only adds.** `C02.baseline_capabilities` (default `[]`) lists extra capabilities
that must also have an enabled provider. The effective requirement is the floor plus that list.
No default, project file or environment variable can remove a floor capability, and an empty
list changes nothing. A baseline capability whose provider is disabled is a failure.

**One enforcement point.** `assembly.plan_assembly` applies the rule. Both `assemble` and
`assemble --check` go through it, so they cannot disagree. `lock create`, `lock verify` and
`config validate` do not check the baseline. A lock can be written for a solution that would not
assemble, which keeps dependency resolution independent of the baseline policy. The failure
kind is `baseline_missing`; the message names the capability and the reason (for example
`required because llm.gateway is present (provided by A01)`). `assemble --check` prints the
baseline it enforced.

**Scaffolds.** `scaffold solution` emits `modules/c01-mock` (contracts.core) and
`modules/baseline-mock` (`MOCK01`, the other five unconditional capabilities), so the scaffold
assembles as written. Replace or remove the mocks as the real modules arrive. Keeping a mock
next to a real provider of the same capability is a `duplicate_provider` failure.

## Assembly

Planning comes first and instantiates nothing. It resolves the dependency graph and the
configuration, checks the baseline, module enablement, provider selection and capability flags,
and resolves every entrypoint. All problems are reported together. Only then are enabled
modules built in dependency order, each with its configuration section and the ports it
requires. A factory that raises is reported as `internal.error` without its message text.

## Limits and feature flags

`policies.max_*` are runtime limits (`Limits.enforce` raises `budget.exceeded` above a limit;
an unknown limit fails closed). `policies.feature_flags` are read as booleans.

## Running the tests

From `packages/c02`:

```sh
uv run --no-sync pytest -q
```

The suite runs the unit, contract and security tiers, all offline. Contract tests carry a
`task` marker (`--require-task-marker`). The E02 test kit is loaded by the root `conftest.py`
(`pytest_plugins`), so the suite behaves the same whether or not the plugin is autoloaded.
Reports go to `.testkit/test-report.json` (git-ignored).

The C01 conformance kit runs as `tests/contract/test_contract_conformance.py`, or:

```sh
uv run --no-sync python -m accel_contract_tools conformance packages/c02
```
