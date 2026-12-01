# C04: authorization and data boundaries

Default-deny authorization for the B03 slice. Every read and write asks `Policy.authorize` first, and
K03 applies `Policy.scope_filter` inside its search, before ranking.

**Status:** built at a minimal level for the B03 walking skeleton. The permission matrix is fixed
code with five actions, and there is no storage or network. Decisions use only the caller's
context and the matrix.

## What it does, in plain words

Knowing who someone is (C03) is not enough. C04 decides what that person may do with each kind of
item. Before the assistant reads a document or sends a question, it asks C04, and C04 answers
allowed or refused. C04 promises three things:

1. **Default deny.** An action that is not in the permission matrix is refused, whatever the caller holds.
2. **Project boundaries first.** The project comes from the caller's context, not from the request.
   A document in another project is refused even when the caller has the right scope.
3. **Exact scopes.** A caller needs the one scope the matrix names for the action. There are no
   wildcard scopes that grant everything.

## How it fits

![C04 overview: the callers that ask, the authorizer and its checks, the matrix it reads and what it returns|700](docs/c04-overview.svg)

The numbers follow one request. The caller asks for a decision (1). The authorizer reads the rule
for the action from the matrix (2), then runs its checks and returns a decision or a refusal (3).
K03 does not ask for a decision; it asks for the project filter through `scope_filter`, a
different call that returns only the caller's project.

## One decision, step by step

![UML sequence of one authorize call, from the request to the decision|700](docs/c04-authorize-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `policy.py` runs them. The
checks stop at the first miss, and that miss is the code the caller receives.

## Try it on its own

`examples/quickstart.py` makes six requests against the policy. It needs no database, no network
and no other module.

```sh
uv run --no-sync python packages/c04/examples/quickstart.py
```

```text
read own document: allowed, needs knowledge:read
read another project: auth.forbidden
ingest without write scope: auth.forbidden
unknown action: auth.forbidden
no valid context: auth.unauthenticated
project filter: {'project_id': 'acme'}
```

In a solution the module is listed in the manifest, and C02 binds it. The B03 solutions list it like this:

```yaml
  - { id: C04, version: 0.1.0 }
```

## Result codes

| Code | When |
|---|---|
| `auth.unauthenticated` | the context is not a valid ExecutionContext |
| `auth.forbidden` | the action is not in the matrix; the resource type does not fit the action; the resource is in another project; the caller lacks the required scope |
| `validation.invalid_input` | the resource has no type or no valid `project_id`, or its `id` is not valid |

`scope_filter` raises a `ContractError` instead of returning a Result: `auth.unauthenticated` for an
unusable context, `validation.invalid_input` for a resource type that is not in the matrix.

- Provides `authz.policy` 0.1.0; requires `contracts.core` ^0.1.0 and `identity.authn` ^0.1.0 (see `module.yaml`).
  The module declares no storage: decisions are computed from the context and the matrix alone.
- Provider: `default` (`src/accel_c04/`). There is no mock provider.
- Port: `src/accel_c04/ports.py` (`Policy`, `ResourceRef`, `ScopeFilter`, `PolicyDecision`).
- Permission matrix: `src/accel_c04/matrix.py`, data validated when the module starts.

## Decisions

`authorize(ctx, action, resource)` returns a C01 `Result`:

- `success` with `data` = `PolicyDecision` (`allowed`, `action`, `resource_type`, `project_id`, `required_scope`);
- `failed` with `auth.forbidden` when the action is not in the matrix, the resource type does not fit the
  action, the resource is in another project, or the caller lacks the required scope;
- `failed` with `auth.unauthenticated` when the context is not a valid ExecutionContext;
- `failed` with `validation.invalid_input` when the resource is malformed.

Rules, in order: default deny; resource type must match the action; **project first** (a resource in
another project is denied whatever scopes the caller holds); then the scope named by the matrix, matched
exactly. There are no wildcard scopes. Reasons never echo another project's identifier.

`scope_filter(ctx, resource_type)` returns `{"project_id": ctx.project_id}`. It does not check scopes;
it always returns the caller's own project. It raises `ContractError` for an unusable context or an
unknown resource type, so a caller that does not handle the exception fails closed.

## The matrix

| Action | Resource type | Scope |
|---|---|---|
| `document.ingest` | `document` | `knowledge:write` |
| `document.delete` | `document` | `knowledge:write` |
| `document.read` | `document` | `knowledge:read` |
| `conversation.send` | `conversation` | `knowledge:read` |
| `conversation.read` | `conversation` | `knowledge:read` |

`create()` refuses to start with an empty matrix, duplicate actions, malformed names or invalid scopes.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | empty settings (the module has none in the skeleton) |
| `src/accel_c04/` | `policy.py`, `matrix.py`, `ports.py`, entrypoints in `__init__.py` |
| `fixtures/c04-01`, `fixtures/c04-03` | C01-format result fixtures |
| `tests/unit`, `tests/contract`, `tests/security`, `tests/integration` | pytest suites |

## Running the tests

```sh
uv run --no-sync pytest -q
uv run --no-sync pytest -q --tier integration
```

The integration tier needs no database; it loads the module through its manifest entrypoints.

Conformance, from the repository root:

```sh
uv run --no-sync python -m accel_contract_tools conformance packages/c04
```
