# Security Policy

## Reporting

Do not open public issues for vulnerabilities. Contact the repository owner privately with reproduction steps, impact, and affected version.

## Deliberate controls

- No arbitrary shell, Python, browser, payment, or real email tool.
- Argon2id passwords and hashed rotating refresh tokens.
- Short-lived JWT access tokens with issuer/audience validation.
- Workspace-scoped resource queries and non-enumerating `404` responses.
- JSON Schema validation at tool boundaries.
- SQL parsing, one-statement/read-only enforcement, and fixed demo execution.
- Approval bound to normalized argument SHA-256.
- Side-effect idempotency keys.
- Opaque artifact keys with traversal checks and forced downloads.
- Safe error envelopes, structured logs, bounded metrics labels.

## Deployment

Replace all development values, restrict CORS and network egress, terminate TLS, use managed encrypted PostgreSQL/Redis, place `/metrics` on an internal network, and run dependency/container scans before production.
