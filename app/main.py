from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.api.router import api_router
from app.core.config import settings
from app.db.session import AsyncSessionFactory, engine

tags_metadata = [
    {"name": "Authentication", "description": "Registration, OAuth2 login, and current user."},
    {
        "name": "Organizations & members",
        "description": "Multi-tenant organizations and role-based member management.",
    },
    {"name": "Tickets", "description": "Tenant-scoped support workflow and comments."},
    {"name": "Audit logs", "description": "Immutable operational history for admins."},
    {"name": "Health", "description": "Container and database health probes."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "A production-minded, multi-tenant customer support API demonstrating secure "
        "authentication, organization-scoped RBAC, workflow rules, and auditability."
    ),
    openapi_tags=tags_metadata,
    lifespan=lifespan,
    contact={"name": "Portfolio project"},
    license_info={"name": "MIT"},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health/live", tags=["Health"])
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["Health"])
async def readiness():
    try:
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ready"}
