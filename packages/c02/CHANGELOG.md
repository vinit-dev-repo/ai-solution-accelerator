# Changelog

## [0.1.0]

- Typed configuration with precedence defaults < project file < environment, and provenance
  for every value (`config validate`, `config show`).
- Environment override syntax `ACCEL__<SECTION>__<KEY>`, typed by the section schema.
- Secret references only: literal credentials are refused; redaction for printing and logging;
  development-only `EnvSecretResolver` that refuses `production`.
- Lockfile: `lock create` and `lock verify`, with a digest of each parsed manifest, build order
  and waves; drift is reported per module, version, digest, wave and solution.
- Static capability discovery and provider selection with capability flags, checked before
  anything is instantiated.
- Assembly: plan first, then instantiate in dependency order; health aggregation.
- Baseline rule as a code floor (`contracts.core`, `identity.authn`, `authz.policy`,
  `audit.sink`, `telemetry.core`, `governance.devsecops`, and `ai.guardrails` when
  `llm.gateway` is present). `C02.baseline_capabilities` only adds. Enforced in assembly only.
- Runtime limits (`max_*`) and feature flags under `policies`.
- Scaffolds: `scaffold module` (passes the C01 conformance kit as generated) and
  `scaffold solution` (assembles against mock providers, including the baseline mock).
- Command line with exit codes 0 (ok), 1 (check failed), 2 (usage or file error).
