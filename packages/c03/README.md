# C03: identity.authn (stub)

Resolves a bearer token to an `ExecutionContext` from static development tokens, and signs demo users in
with a password and a session token. Every token and password value comes from an environment variable
through a `secret://` reference. The stub refuses to start when `environment` is `production`.

The full module adds OIDC discovery and JWKS validation, service credentials with API-key scopes, identity
mapping and project membership, and a real credential store (C03-01 to C03-05).

**Status:** stub behind the real interface. It has development tokens and demo users only, with
in-memory sessions. There is no OIDC, no JWKS and no real credential store yet.

## What it does, in plain words

Before a solution does any work for someone, it has to know who is asking. C03 answers that
question. A caller presents a bearer token (a long secret string that stands for a person or a
service), and C03 returns who it is and which project and scopes it may use. A person can also
sign in with a username and password and get a session token that expires. It promises three things:

1. **The same error for every failed sign-in.** An unknown user and a wrong password look the same,
   so an outsider cannot learn which usernames exist.
2. **Repeated guessing is slowed down.** After `login_max_failures` failures in a row, a username is
   refused for `login_lockout_s` seconds, even with the right password. Other usernames are not affected.
3. **No secret is printed or stored in plain text.** Passwords and tokens come from environment
   variables, and the session store keeps only a digest (a fixed fingerprint) of each session token.

## How it fits

C10, the HTTP API, checks the bearer token on each request through `authenticate` and mounts the
sign-in and sign-out routes through `login` and `logout`. The solution's demo server calls
`authenticate` directly. Settings arrive from C02, and the port types come from C01.

## One sign-in, step by step

![UML sequence of one successful sign-in in C03, from the login route to the stored session|700](docs/c03-login-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `login()` runs them. A locked
name stops at step 2 with `rate_limit.exceeded`. A wrong password is counted and returns the same
`auth.unauthenticated` as an unknown user.

## Try it on its own

`examples/quickstart.py` runs C03 alone with two development secrets set in a dictionary, so it needs
no database and no network. The values in it are made-up examples.

```sh
uv run --no-sync python packages/c03/examples/quickstart.py
```

```text
token: success
bad token: auth.unauthenticated
login: success as alice
session: alice
logout: True
after logout: auth.unauthenticated
locked, right password: rate_limit.exceeded
```

In a solution, C02 builds C03 from the manifest. The B03 solutions list it like this:

```yaml
  - { id: C03, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `auth.unauthenticated` | an unknown or invalid token; a session that is not live (expired or logged out); a wrong password or an unknown user; `logout` of a token that is not a live session |
| `rate_limit.exceeded` | the username is locked after too many failed sign-ins |
| `validation.invalid_input` | `login` got a username or password that is not a string |
| `policy.blocked` | raised at start-up, not in a result, when `environment` is `production` |

- Provides `identity.authn` 0.1.0, requires `config.composition` and `contracts.core` (see `module.yaml`).
- Settings: `config.schema.json`. Override with `ACCEL__C03__<KEY>`.
- Provider: `default` (`src/accel_c03`). It is the only provider, so there is no mock package.
- Token value for `secret://c03/dev-admin` is read from `ACCEL_SECRET_C03_DEV_ADMIN`.

## Port

```python
class Authenticator(Protocol):
    def authenticate(self, token: str) -> Result[ExecutionContext]: ...
    def login(self, username: str, password: str) -> Result[Session]: ...
    def logout(self, token: str) -> Result[bool]: ...
```

`Session` is `{token, expires_at, project_id, actor_id}`. `expires_at` is UTC, `YYYY-MM-DDTHH:MM:SSZ`.

| Call | Success | Failure |
|---|---|---|
| `authenticate(token)` | context of a live session token or of a configured development token | `auth.unauthenticated` |
| `login(username, password)` | a new session (random `secrets.token_urlsafe(32)` token) | `auth.unauthenticated` for an unknown user and a wrong password alike (same message); `rate_limit.exceeded` while the username is locked; `validation.invalid_input` for non-string arguments |
| `logout(token)` | `True`; the session is revoked | `auth.unauthenticated` for a token that is not a live session (including a development token and an expired session) |

## Demo users and sessions

- `users` maps a username to `{password, project_id, actor_id, scopes, actor_type?}`. `password` is a `secret://`
  reference, read from its environment variable. A missing or empty variable means that user cannot log in.
- Passwords and tokens are compared with `hmac.compare_digest`. An unknown user does comparable work, so the
  timing does not show it is unknown.
- A session lives in memory for `session_ttl_s` seconds. The authenticator keeps only the SHA-256 digest of
  each session token, so a dump of its state holds no live token. Expired sessions are refused.
- Repeated failures for one username (`login_max_failures` in a row) lock that username for
  `login_lockout_s` seconds. The lock applies even with the right password. Other usernames are unaffected.
  The counters are in memory and per process.
- This module writes no log line and no telemetry. No result, error, `repr` or attribute carries a password
  or a token value.

## Settings (new in this revision)

| Key | Allowed values | Default | Meaning |
|---|---|---|---|
| `users` | object: username to `{password, project_id, actor_id, scopes, actor_type?}` | `{}` | demo users; `password` is a `secret://` reference |
| `session_ttl_s` | integer 60 to 86400 | 3600 | lifetime of a session token |
| `login_max_failures` | integer 1 to 100 | 5 | failed logins for one username before it is locked |
| `login_lockout_s` | integer 1 to 86400 | 300 | how long a locked username is refused |

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_c03/ports.py` | `Authenticator` protocol, `Session` |
| `src/accel_c03/__init__.py` | development authenticator, sessions, lockout, `create`, `health` |
| `fixtures/c03-06/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites (offline) |

## Run the tests

```sh
uv run --no-sync pytest -q
```
