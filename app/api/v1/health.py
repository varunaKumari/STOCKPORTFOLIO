import logging
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/healthz", response_model=HealthResponse)
@router.get("/api/v1/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    """Check API and PostgreSQL database connectivity."""
    try:
        await db.execute(text("SELECT 1"))
        return HealthResponse(
            ok=True,
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="connected",
        )
    except Exception as exc:
        logger.error("Health check failed: %s", exc)
        return HealthResponse(
            ok=False,
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="disconnected",
        )
