from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.core.config import Settings, get_settings
from docupulse.core.database import get_db_session
from docupulse.schemas.health import HealthResponse

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness probe verifying the FastAPI process is alive."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.environment,
        configured_model=settings.gemini_model,
        database="ok",
    )


@router.get("/health/ready", response_model=HealthResponse)
async def readiness_check(
    response: Response,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> HealthResponse:
    """Readiness probe verifying the database responds to a `SELECT 1` query.

    WHY: Docker Compose, Nginx, and the React frontend call `/health/ready`
    to confirm both the API server and its database are ready for traffic.
    """
    try:
        await session.execute(text("SELECT 1"))
        db_status = "ok"
        overall = "ok"
    except Exception:
        db_status = "unavailable"
        overall = "degraded"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status=overall,
        app_name=settings.app_name,
        environment=settings.environment,
        configured_model=settings.gemini_model,
        database=db_status,
    )
