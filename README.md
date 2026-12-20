# SupportFlow API

![SupportFlow API portfolio cover](docs/assets/supportflow-cover.png)

SupportFlow is a portfolio-grade, multi-tenant customer support backend. It demonstrates the engineering boundaries that matter in a real SaaS API: secure authentication, organization-scoped roles, tenant isolation, guarded workflow transitions, auditability, migrations, integration tests, containers, and CI.

This is intentionally more than a CRUD demo. A customer can see only their own tickets, an agent can manage the queue without gaining admin access, and every meaningful write creates an organization-scoped audit event.

## What this project proves

- **Authentication:** OAuth2 password flow, Argon2 password hashing, signed JWT access tokens.
- **Authorization:** `owner`, `admin`, `agent`, and `customer` roles stored per organization.
- **Tenant isolation:** organization membership is checked before every tenant-scoped query.
- **Business rules:** explicit ticket state transitions and staff-only assignment.
- **Privacy:** internal comments are never returned to customers.
- **Persistence:** async SQLAlchemy 2.0, PostgreSQL, indexes, constraints, and Alembic.
- **Quality:** async API integration tests, coverage gate, Ruff, migration validation, and image build in CI.
- **Operations:** non-root container, health probes, request IDs, CORS configuration, and deterministic demo data.

## Architecture

```mermaid
flowchart LR
    Client[API client] --> FastAPI[FastAPI routes]
    FastAPI --> Auth[JWT + tenant RBAC]
    Auth --> Domain[Workflow rules]
    Domain --> ORM[SQLAlchemy async sessions]
    ORM --> DB[(PostgreSQL)]
    Domain --> Audit[(Audit log)]
    Alembic[Alembic migrations] --> DB
    Tests[pytest integration tests] --> FastAPI
```

```text
app/
├── api/            # route composition and request dependencies
├── core/           # typed settings and security primitives
├── db/             # SQLAlchemy base and async session lifecycle
├── models/         # relational domain model and enums
├── schemas/        # validated request/response contracts
├── services/       # reusable application behavior (audit events)
└── cli/            # idempotent demo-data seeding
alembic/            # versioned PostgreSQL schema
tests/              # end-to-end API behavior against an isolated DB
```

More detail: [architecture decisions](docs/architecture.md) and [security model](docs/security.md).

## Run with Docker

Requirements: Docker Engine with Compose v2.

```bash
docker compose up --build
```

Compose waits for PostgreSQL, applies Alembic migrations once, and then starts the API.

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Liveness: <http://localhost:8000/health/live>
- Database readiness: <http://localhost:8000/health/ready>

<details>
<summary><strong>Swagger UI preview</strong></summary>

![SupportFlow interactive API documentation](docs/assets/supportflow-swagger.png)

</details>

Load a realistic, repeatable demo dataset:

```bash
docker compose exec api python -m app.cli.seed_demo
```

Demo users all use `DemoPass123!`:

| Role | Email | What it demonstrates |
|---|---|---|
| Owner | `owner@demo.test` | member management and audit access |
| Agent | `agent@demo.test` | ticket assignment, status changes, internal notes |
| Customer | `customer@demo.test` | self-service ticket access and public replies |

Use the email as the OAuth2 `username` in Swagger's **Authorize** dialog.

## Local development

Python 3.12 and a PostgreSQL instance are recommended.

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Run the same quality checks used by CI:

```bash
make lint
make test
```

Tests use an isolated async SQLite database by default for fast local feedback. Set `TEST_DATABASE_URL` to run the same suite against PostgreSQL; CI applies the full migration chain and runs all integration tests against PostgreSQL 17.

## API tour

| Capability | Endpoint | Access |
|---|---|---|
| Register tenant | `POST /api/v1/auth/register` | Public |
| Get current user | `GET /api/v1/auth/me` | Authenticated |
| List organizations | `GET /api/v1/organizations` | Authenticated memberships |
| Add/list members | `/api/v1/organizations/{id}/members` | Owner, admin |
| Create/list tickets | `/api/v1/organizations/{id}/tickets` | Organization member |
| Update ticket workflow | `PATCH .../tickets/{ticket_id}` | Owner, admin, agent |
| Public/internal comments | `.../tickets/{ticket_id}/comments` | Visibility enforced by role |
| Review audit history | `/api/v1/organizations/{id}/audit-logs` | Owner, admin |

Pagination uses `limit` and `offset`. The ticket list supports `status`, `priority`, and `assignee_id` filters. Error responses use appropriate `401`, `403`, `404`, `409`, and `422` semantics; cross-tenant access intentionally returns `404` to avoid resource discovery.

## Core authorization matrix

| Action | Owner | Admin | Agent | Customer |
|---|:---:|:---:|:---:|:---:|
| Create a ticket | ✓ | ✓ | ✓ | ✓ |
| View all organization tickets | ✓ | ✓ | ✓ | Own only |
| Assign/update a ticket | ✓ | ✓ | ✓ | — |
| Read/write internal comments | ✓ | ✓ | ✓ | — |
| Manage members | ✓ | ✓ | — | — |
| Change owner roles | ✓ | — | — | — |
| Read audit logs | ✓ | ✓ | — | — |

## Ticket workflow

```text
open ──> in_progress ──> resolved ──> closed
 │           │              │
 └──> closed └──> open      └──> in_progress
closed ──> open
```

Invalid transitions return `409 Conflict`; they are not silently accepted.

## CI pipeline

Every push and pull request runs:

1. Python 3.12 dependency installation with cache.
2. Ruff lint and formatting checks.
3. Full Alembic upgrade against a PostgreSQL service container.
4. Async pytest suite with an 80% coverage gate.
5. Production Docker image build.

## Deliberate scope

Access tokens are intentionally short-lived and stateless for this showcase. A production deployment would add refresh-token rotation/revocation, rate limiting at the edge, secret-manager integration, structured log shipping, and a managed PostgreSQL backup policy. These are documented as operational extensions rather than faked inside a compact portfolio repository.

## License

[MIT](LICENSE)
