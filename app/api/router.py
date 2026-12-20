from fastapi import APIRouter

from app.api.routes import audit, auth, organizations, tickets

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(tickets.router)
api_router.include_router(audit.router)
