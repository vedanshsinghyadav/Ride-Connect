import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from app.core.config import get_settings
from app.modules.auth.router import router as auth_router
from app.modules.chat.router import router as chat_router
from app.modules.contributions.router import router as contributions_router
from app.modules.discovery.router import router as discovery_router
from app.modules.join_requests.router import router as join_requests_router
from app.modules.notifications.router import router as notifications_router
from app.modules.places.router import router as places_router
from app.modules.rides.router import router as rides_router
from app.modules.vehicles.router import router as vehicles_router
from app.modules.verification.router import router as verification_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="RideConnect API",
        version="0.3.0",
        description=(
            "Student Ride Discovery & Sharing Platform (UPES & Dehradun) — "
            "EXISTING_CAB, PERSONAL_VEHICLE and PLANNED_TRIP"
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(DataError)
    async def refuse_unstorable_text(request: Request, exc: DataError) -> JSONResponse:
        """PostgreSQL cannot store some input, such as text with a null character. That is not a server fault."""
        logger.warning("Refused data the database cannot store: %s", exc.orig)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": "The request contains a value that cannot be stored"},
        )

    @app.get(f"{settings.API_V1_PREFIX}/health", tags=["System"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "rideconnect-backend"}

    app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
    app.include_router(verification_router, prefix=settings.API_V1_PREFIX)
    app.include_router(vehicles_router, prefix=settings.API_V1_PREFIX)
    app.include_router(places_router, prefix=settings.API_V1_PREFIX)
    app.include_router(rides_router, prefix=settings.API_V1_PREFIX)
    app.include_router(discovery_router, prefix=settings.API_V1_PREFIX)
    app.include_router(join_requests_router, prefix=settings.API_V1_PREFIX)
    app.include_router(contributions_router, prefix=settings.API_V1_PREFIX)
    app.include_router(chat_router, prefix=settings.API_V1_PREFIX)
    app.include_router(notifications_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
