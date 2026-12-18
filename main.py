import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    analytics,
    auth,
    etl,
    health,
    portfolio,
    stocks,
    transactions,
    watchlists,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware
from app.services.auth import AuthService
from app.services.etl import ETLService

setup_logging()
logger = logging.getLogger(__name__)


async def _ensure_demo_user() -> None:
    """Create the default StockPortfolio demo user idempotently on startup."""
    async with AsyncSessionLocal() as db:
        auth_service = AuthService(db)
        existing = await auth_service.get_user_by_email(settings.DEMO_USER_EMAIL)
        if not existing:
            await auth_service.create_user(
                email=settings.DEMO_USER_EMAIL,
                password=settings.DEMO_USER_PASSWORD,
                full_name=settings.DEMO_USER_FULL_NAME,
            )
            logger.info("Initialized StockPortfolio demo user: %s", settings.DEMO_USER_EMAIL)


async def _periodic_etl_loop(interval_minutes: int) -> None:
    """Background loop for periodic incremental ETL refreshes."""
    etl_service = ETLService()
    while True:
        await asyncio.sleep(interval_minutes * 60)
        try:
            await etl_service.run_etl()
        except Exception as exc:
            logger.error("Scheduled ETL run failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize schema, seed demo user, and run startup ETL."""
    logger.info("Starting %s v%s...", settings.APP_NAME, settings.APP_VERSION)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database schema verified")

    await _ensure_demo_user()

    etl_service = ETLService()
    await etl_service.run_etl()
    logger.info("Startup ETL completed successfully")

    scheduler_task = None
    if settings.ETL_SCHEDULE_ENABLED:
        scheduler_task = asyncio.create_task(
            _periodic_etl_loop(settings.ETL_SCHEDULE_INTERVAL_MINUTES)
        )
        logger.info(
            "Periodic ETL scheduler enabled (every %d minutes)",
            settings.ETL_SCHEDULE_INTERVAL_MINUTES,
        )

    yield

    if scheduler_task is not None:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass

    logger.info("Shutting down %s...", settings.APP_NAME)
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)
register_exception_handlers(app)

# Health endpoints (/healthz and /api/v1/health)
app.include_router(health.router, tags=["Health"])

# Versioned v1 REST API routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(portfolio.router, prefix="/api/v1/portfolio", tags=["Portfolio"])
app.include_router(transactions.router, prefix="/api/v1/transactions", tags=["Transactions"])
app.include_router(stocks.router, prefix="/api/v1/stocks", tags=["Stocks"])
app.include_router(watchlists.router, prefix="/api/v1/watchlists", tags=["Watchlists"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(etl.router, prefix="/api/v1/etl", tags=["ETL"])

# Backward-compatible unversioned aliases (excluded from OpenAPI schema)
app.include_router(auth.router, prefix="/auth", include_in_schema=False)
app.include_router(portfolio.router, prefix="/portfolio", include_in_schema=False)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
    )
