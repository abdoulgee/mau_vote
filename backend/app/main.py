from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import new_session
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.media import MEDIA_URL_PREFIX
from app.core.middleware import RequestContextMiddleware
from app.modules.audit import router as audit_router
from app.modules.auth import router as auth_router
from app.modules.candidates import router as candidates_router
from app.modules.departments import router as departments_router
from app.modules.elections import router as elections_router
from app.modules.positions import router as positions_router
from app.modules.reports import router as reports_router
from app.modules.results import router as results_router
from app.modules.settings import router as settings_router
from app.modules.system_admin import router as system_admin_router
from app.modules.university import router as university_router
from app.modules.voter_registry import router as registry_router
from app.modules.voting import router as voting_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.env != "test":
        configure_logging(settings.log_level)

    docs_enabled = not settings.is_production
    app = FastAPI(
        title="MAU VOTE API",
        version="0.1.0",
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    # Routers are grouped by audience. Each admin/elcom router carries its role
    # dependency at router level (see app.modules.auth.deps).
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(auth_router.router)
    api.include_router(system_admin_router.router)
    api.include_router(departments_router.admin_router)
    api.include_router(audit_router.admin_router)
    api.include_router(elections_router.admin_router)
    api.include_router(elections_router.admin_candidates_router)
    api.include_router(departments_router.elcom_router)
    api.include_router(audit_router.elcom_router)
    api.include_router(elections_router.elcom_router)
    api.include_router(positions_router.router)
    api.include_router(candidates_router.router)
    api.include_router(registry_router.elcom_router)
    api.include_router(registry_router.admin_router)
    api.include_router(elections_router.public_router)
    api.include_router(registry_router.public_router)
    api.include_router(voting_router.elcom_router)
    api.include_router(voting_router.admin_router)
    api.include_router(voting_router.public_router)
    api.include_router(results_router.elcom_router)
    api.include_router(results_router.admin_router)
    api.include_router(reports_router.router)
    api.include_router(reports_router.elcom_router)
    api.include_router(settings_router.router)
    api.include_router(university_router.admin_router)
    api.include_router(university_router.public_router)
    api.include_router(results_router.public_router)
    app.include_router(api)

    if not settings.is_production:
        # In production Nginx serves /media straight from the shared volume.
        settings.media_root.mkdir(parents=True, exist_ok=True)
        app.mount(MEDIA_URL_PREFIX, StaticFiles(directory=settings.media_root), name="media")

    @app.get("/api/health", include_in_schema=False)
    def health() -> dict[str, str]:
        with new_session() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app
