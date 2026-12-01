# I01

Outbound HTTP transport (`connectors.http`). Stub: an httpx wrapper that contacts only hosts named in `allowed_hosts` (default: none), ignores proxy environment variables, returns redirects instead of following them, takes its timeout from the call or the config (never longer than the context deadline) and does not retry. A timeout or broken connection on a POST or PATCH is reported as `uncertain`, because the write may have reached the server; a connect error is `failed`, because nothing was sent. The full module adds the timeout and backoff policy with retries, pagination helpers, OAuth, API-key and basic-auth strategies, rate-limit handling with a circuit breaker, normalised error mapping and the mock-transport sandbox contract kit.

**Status:** stub behind the real interface (`connectors.http` 0.1.0), version 0.1.0. A plain httpx
wrapper with a host allow-list. No retries, backoff, pagination, OAuth, rate limits or circuit breaker yet.

## What it does, in plain words

The assistant sometimes calls other web services, such as a hosted embedding service. I01 is the
one door out. Before any request leaves, it checks the address against a list the solution
owns. Anything not on that list is refused, and nothing is sent.

Three promises hold:

1. **Default deny.** With no hosts in `allowed_hosts`, the transport contacts no host at all.
   A host that is not on the list gets `policy.blocked` before any connection is opened.
2. **No surprise writes.** Redirects are returned, not followed, and proxy settings in the
   environment are ignored, so a request goes where the solution said and nowhere else.
3. **Unknown writes are not reported as failed.** A POST or PATCH that times out or breaks after
   it may have been sent is `uncertain`, so the caller checks before it repeats the write.

## How it fits

![I01 overview: the A01 Voyage adapter sends a request through the transport, which checks it against the allow-list and returns one Result|700](docs/i01-overview.svg)

The A01 Voyage adapter is the only module that calls `connectors.http` today, to send embedding
requests when `embedding_provider` is `voyage`. The transport checks the request and sends it to
the remote host, then returns one C01 Result. The dashed box is a port that I01 declares but the
stub does not call.

## One request, step by step

![UML sequence of one outbound request in I01|700](docs/i01-request-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `HttpTransportStub.request`
runs them. A refused host or a bad URL returns `failed` at step 3, and nothing is sent.

## Try it on its own

`examples/quickstart.py` runs I01 alone. It passes an `httpx.MockTransport` in place of the
network, the same offline stand-in the tests use, so no request leaves the machine. The stub calls
no other ports, so there is nothing else to stand in for.

```sh
uv run --no-sync python packages/i01/examples/quickstart.py
```

```text
GET: success 200 {'title': 'Staff handbook'}
other host: policy.blocked
POST timeout: uncertain outcome.uncertain
```

The module is chosen in a solution manifest. The real line from `solutions/b03/solution.yaml`:

```yaml
modules:
  - { id: I01, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `validation.invalid_input` | the method is not GET, HEAD, POST, PUT, PATCH or DELETE; the URL is not valid; the scheme is not http or https, or there is no host; the URL carries a user name or password; the context deadline is not a UTC ISO 8601 timestamp (text that does not parse, or no UTC offset) |
| `policy.blocked` | the host is not in `allowed_hosts` (checked before any request) |
| `timeout.deadline_exceeded` | the context deadline has already passed, or a GET, HEAD, PUT or DELETE timed out |
| `dependency.unavailable` | the host could not be reached (connect error), or a GET, HEAD, PUT or DELETE failed in transport |
| `outcome.uncertain` (Result status `uncertain`) | a POST or PATCH timed out or failed in transport after it may have been sent; `reconciliation_ref` is the request id |

A response with any HTTP status, including 404 or 500, is a `success` Result. The status is in
`data.status`, so the caller reads it from there.

## Provides and settings

- Provides `connectors.http` 0.1.0; requires `contracts.core`, `config.composition` and `secrets.store` (see `module.yaml`).
- Settings: `config.schema.json` (`allowed_hosts`, `default_timeout_s`). Override with `ACCEL__I01__<KEY>`.
- Providers: `default` (`src/accel_i01`). The factory takes an optional httpx transport for tests; the solution never sets it.
- Tests use `httpx.MockTransport` only. No offline test reaches the network.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_i01/ports.py` | `HttpTransport`, `HttpResult` |
| `src/accel_i01/transport.py` | the httpx transport and the allow-list |
| `fixtures/i01-07/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
uv run --no-sync pytest -q
```
