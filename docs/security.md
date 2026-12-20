# Security model

## Authentication

Passwords are hashed with pwdlib's recommended Argon2 configuration. JWT access tokens contain only a user identifier, issue time, expiry, and token type. Authorization is resolved from current database state on each request, so a membership role change takes effect without waiting for token expiry.

The provided secret is safe only for local development. Production must inject a long random value from a secret manager and terminate TLS before requests reach the API.

## Authorization

Authentication and authorization are separate checks:

1. Validate token signature, type, expiry, and subject.
2. Load the active user.
3. Load that user's membership for the requested organization.
4. Apply the action-specific role rule.
5. Scope the resource query to the organization and, for customers, the requester.

This order avoids trusting role claims embedded in a potentially stale token.

## Data exposure controls

- Cross-tenant resources are hidden with `404` responses.
- Customer ticket queries add `requester_id = current_user.id`.
- Customer comment queries add `is_internal = false`.
- Response schemas avoid exposing password hashes or unrelated ORM relationships.
- Request bodies have explicit lengths and enum constraints.

## Production hardening roadmap

- Refresh-token rotation with reuse detection and server-side revocation.
- Per-IP and per-account rate limits on registration and login.
- Verified email invitations instead of admin-created temporary passwords.
- Centralized structured logs, metrics, tracing, and alerting.
- Managed secrets, TLS, database encryption, backups, and restore drills.
- Dependency and container vulnerability scanning in CI.

