# Changelog

## [0.1.0]

- Default-deny `Policy.authorize` against a permission matrix held as data and validated at start.
- Project boundary enforced before scope checks: a resource in another project is denied whatever scopes
  the caller holds.
- `Policy.scope_filter` returns the caller's own project; it fails closed for unusable contexts.
- Decisions are C01 results: `success` with a `PolicyDecision`, or `failed` with `auth.forbidden`,
  `auth.unauthenticated` or `validation.invalid_input`.
