# E01

Telemetry (`telemetry.core`). Stub: each event and usage record is written as one JSON line to stdout or stderr, with `trace_id`, `project_id` and a UTC timestamp, after the C02 redaction rules are applied. The most recent records are kept in memory for tests. The full module adds OpenTelemetry instrumentation, metrics for errors, latency and queue depth, cost attribution, dashboards and alert routing.

- Provides `telemetry.core` 0.1.0; requires `contracts.core` and `config.composition` (see `module.yaml`).
- Implements the `Telemetry` port from C01 (`event`, `usage`); `src/accel_e01/ports.py` re-exports it.
- Settings: `config.schema.json` (`output`, `keep_last`). Override with `ACCEL__E01__<KEY>`.
- Providers: `default` (`src/accel_e01`).

**Status:** stub behind the real interface, version 0.1.0. It writes JSON lines and keeps records
in memory; the OpenTelemetry, metrics, cost and alert parts are not built yet.

## What it does, in plain words

Every module in the kit can report what happened: a conversation turn, a model call, a document
loaded. E01 is the place those reports go. Each report becomes one line of JSON with the time,
the trace and the project it belongs to, so a line can be found later and tied to one request.

Three promises hold:

1. **Secrets do not leak into the output.** Every value passes the C02 redaction rules first: a
   key-looking value, a password field or a `secret://` reference is replaced before anything is written.
2. **Bad reports are refused, not half-written.** An empty event name, or a usage record that does not
   match the usage-event schema, raises an error and writes nothing.
3. **Every line says where it came from.** Each record carries the trace id, the request id, the
   project id and a UTC timestamp.

## How it fits

![E01 overview: callers, the telemetry module, the two ports it requires and its outputs|700](docs/e01-overview.svg)

The numbers follow one event. A module reports it (1); E01 checks the usage record against the
contract when it is a usage report (2); every value is redacted (3); the line is written to the
output and kept in memory (4 and 5). Records never leave the process unless the output stream is
collected somewhere else.

## One event, step by step

![UML sequence of one event call in E01|700](docs/e01-event-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `_emit` runs them. A usage
record follows the same path, with one extra schema check before the first step. Nothing is
returned to the caller, so the call only succeeds or raises.

## Try it on its own

`examples/quickstart.py` writes two events to stdout with the default settings. It needs no
database and no network.

```sh
uv run --no-sync python packages/e01/examples/quickstart.py
```

```text
{"attributes": {"document_id": "handbook", "size": 12}, "kind": "event", "name": "document.ingested", "project_id": "acme", "request_id": "req-1", "timestamp": "2026-12-01T11:11:17.118Z", "trace_id": "trace-0001"}
{"attributes": {"password": "***", "reference": "secret://***"}, "kind": "event", "name": "llm.call", "project_id": "acme", "request_id": "req-1", "timestamp": "2026-12-01T11:11:17.119Z", "trace_id": "trace-0001"}
2 records kept in memory
the password field is now: ***
```

The timestamps change on every run. The password and the reference are redacted in both the
output and the memory copy.

In a solution, E01 is selected by the manifest and its settings come from the configuration:

```yaml
modules:
  - { id: E01, version: 0.1.0 }
```

## Result codes

Errors are raised as `ContractError` (from `accel_contracts.errors`).

| Code | When |
|---|---|
| `validation.invalid_input` | `output` is not `stdout` or `stderr`; `keep_last` is not a positive integer; the event name is empty or not text; a usage record does not match the `usage-event` schema (`SchemaValidationError`, a subclass) |

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_e01/` | the telemetry implementation |
| `fixtures/e01-01/{valid,invalid}/` | golden fixtures in the C01 fixture format (usage events) |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
uv run --no-sync pytest -q
```
