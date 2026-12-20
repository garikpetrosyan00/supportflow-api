# Architecture decisions

## Why a support platform?

A helpdesk is small enough to understand quickly but contains realistic backend boundaries: multiple tenants, different user capabilities, private versus public data, assignment, state transitions, filtering, pagination, and an audit trail. Those boundaries demonstrate more engineering judgment than an unconstrained CRUD resource.

## Request and transaction lifecycle

Each request receives a dedicated `AsyncSession` through a FastAPI dependency. Writes modify the domain entity and append its audit record in the same database transaction, so a successful response cannot exist without its audit event. SQLAlchemy sessions are never shared between concurrent requests.

## Tenant boundary

Roles belong to a `Membership`, not to a global `User`. The organization path parameter is resolved together with the authenticated user's membership before route logic runs. Every tenant-owned resource query also includes its `organization_id`; possession of a UUID alone never grants access.

Cross-tenant attempts return `404 Not Found` rather than `403 Forbidden`. This prevents callers from using response differences to discover organizations or tickets they do not belong to.

## Domain invariants

- Organization slug and user email are unique.
- A user can have only one membership in an organization.
- An assignee must be staff in the same organization.
- Customers see only tickets they requested.
- Customers cannot create or read internal comments.
- Ticket statuses follow an explicit transition graph.
- Admins cannot promote or demote owners; only an owner can change owner roles.
- Owners cannot accidentally demote themselves through the API.

## Persistence and migrations

PostgreSQL is the production database. Foreign keys define explicit delete behavior, list queries have composite indexes for their primary access paths, and enum values are constrained in the schema. Alembic owns all schema changes; application startup does not call `create_all`.

## Testing strategy

The integration suite exercises HTTP requests through the ASGI application and real SQLAlchemy mappings. It verifies authentication, duplicate conflicts, tenant non-disclosure, role enforcement, internal-comment privacy, workflow transitions, and audit history. CI separately validates that migrations apply cleanly to PostgreSQL.

