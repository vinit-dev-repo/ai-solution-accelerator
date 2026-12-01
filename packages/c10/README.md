# C10

HTTP API surface (`api.http`). Stub: a Starlette application that requires a bearer token on every route unless the route is public (checked through C03), maps a C01 Result to an HTTP status, and serves a public `GET /healthz`. The full module adds the OpenAPI conventions, request-size and rate limits, CORS, async job endpoints, generated SDKs and readiness checks.

**Status:** stub behind the real interface (`api.http` 0.1.0), version 0.1.0. A Starlette app with
a bearer check and the Result-to-status map. No OpenAPI, rate limits, CORS or readiness checks yet.

## What it does, in plain words

The assistant's features reach users over HTTP: a browser or an API client sends a request, and
the module that owns the feature answers it. C10 is the front door. It checks that the caller
is signed in, passes the request to the right handler, and turns the handler's answer into an
HTTP status and a JSON body.

Three promises hold:

1. **No token, no handler.** Every route except the public ones checks the bearer token through
   the identity port (C03) before a handler runs. A bad or missing token gets 401.
2. **Results keep their meaning.** Success is 200, accepted, pending approval and uncertain are
   202, and a failure uses the status its error code has in the taxonomy.
3. **Errors do not leak internals.** A `ContractError` returns its code and message. Any other
   exception becomes `internal.error` with no text, so a driver message never reaches the client.

## How it fits

![C10 overview: B03 and M01 add their routes on the HTTP surface, which checks the token through C03 and sends each reply to the HTTP client|700](docs/c10-overview.svg)

B03 and M01 register their routes on C10 with `add_route`. C10 checks each request's body size
and bearer token, then calls the route's handler. The dashed box is a port that C10 declares but
the stub does not call.

## One authenticated request, step by step

![UML sequence of one authenticated request in C10|700](docs/c10-request-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `HttpService` runs them. A
body that is too large or a token that fails stops the request before the handler runs.

## Try it on its own

`examples/quickstart.py` runs C10 alone in process with `starlette.testclient`. The identity port is
a stand-in that knows one token. No server is started and no network is used.

```sh
uv run --no-sync python packages/c10/examples/quickstart.py
```

```text
healthz: 200 {'status': 'ok'}
search: 200 {'project': 'acme', 'query': 'refunds'}
missing q: 422 validation.invalid_input
no token: 401 auth.unauthenticated
```

The module is chosen in a solution manifest. The real line from `solutions/b03/solution.yaml`:

```yaml
modules:
  - { id: C10, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `auth.unauthenticated` | a route needs a token and the header is missing, not `Bearer`, malformed, or not accepted by C03 (401) |
| `validation.invalid_input` | the request body is larger than `max_body_bytes` (422); or a login body that is not exactly `username` and `password`, both strings |
| `validation.malformed_request` | the request body is not valid JSON (400) |
| `resource.conflict` | `add_route` for a path already registered, or for a reserved path `/healthz`, `/auth/login` or `/auth/logout` (raised at registration) |
| `dependency.unavailable` | `create` with no `identity.authn` bound: the API does not start (raised) |
| `internal.error` | a handler raised an exception that is not a `ContractError`, or returned something that is not a Result or an HTTP response (500); only the code is returned |
| `rate_limit.exceeded` | the login route, when C03 refuses after repeated failures (passed through from C03) |

A handler's own Result is sent with the status its state or error code gives, and its code and
message are sent unchanged.

## Provides and settings

- Provides `api.http` 0.1.0; requires `identity.authn`, `authz.policy`, `contracts.core` and `config.composition` (see `module.yaml`).
- Handlers get an `HttpRequest` and return an `HttpResponse` or a C01 Result. Result states map to 200 (success), 202 (accepted, pending approval, uncertain) or the taxonomy status (failed).
- `add_route(method, path, handler, *, public=False)`. A route is authenticated unless `public=True`; a public route is called with `ctx` None and must never read project data. The solution uses it only for the static demo page `GET /`.
- A handler may return an `HttpResponse` whose `body` is a `str` or `bytes` with a `content-type` header: it is sent raw, with that content type. Any other body is JSON-encoded, so C01 Results are unchanged.
- Session routes (C03-02): when `identity.authn` has `login` and `logout`, `POST /auth/login` is registered as the second public route (body `{"username": str, "password": str}`, exactly those two keys; the identity port answers with a Result, `auth.unauthenticated` or `rate_limit.exceeded` on failure). `POST /auth/logout` needs a bearer token and revokes it; C10 reads the token itself, so handlers never see it. Both responses carry `Cache-Control: no-store`. The paths `/healthz`, `/auth/login` and `/auth/logout` cannot be registered by other modules.
- Settings: `config.schema.json` (`max_body_bytes`). Override with `ACCEL__C10__<KEY>`.
- Providers: `default` (`src/accel_c10`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c10/ports.py` | `HttpRequest`, `HttpResponse`, `HttpApp` |
| `src/accel_c10/app.py` | Starlette service, bearer check, Result mapping |
| `fixtures/c10-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (TestClient only; no server is started) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
