"""Top-level API router. Feature routers are registered here as milestones add them."""

from fastapi import APIRouter

from app.api.routes import analysis, auth, casework, evidence, health, investigations

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(investigations.router)
api_router.include_router(evidence.router)
api_router.include_router(analysis.router)
api_router.include_router(casework.router)
