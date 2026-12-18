from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    # Application
    APP_NAME: str = "StockPortfolio"
    APP_VERSION: str = "2.0.0"
    APP_DESCRIPTION: str = (
        "A stock portfolio management and investment analytics backend that provides "
        "secure authentication, stock market data ingestion, portfolio management, "
        "transaction tracking, historical price analysis, and investment performance calculations."
    )
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:8000"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://stockportfolio:stockportfolio@db:5432/stockportfolio"
    TEST_DATABASE_URL: str | None = None

    # Security / JWT
    SECRET_KEY: str = "change-this-stockportfolio-secret-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # ETL Configuration
    TICKER_API_SOURCE: str = "yfinance"
    TICKERS: str = "AAPL,GOOGL,MSFT,AMZN,TSLA,META,NVDA,JPM,V,WMT"
    ETL_USE_MOCK_DATA: bool = False
    ETL_LOOKBACK_DAYS: int = Field(default=90, ge=7, le=3650)
    ETL_CONCURRENCY: int = Field(default=3, ge=1, le=10)
    ETL_SCHEDULE_ENABLED: bool = False
    ETL_SCHEDULE_INTERVAL_MINUTES: int = Field(default=360, ge=5)

    # Simulated Trading & Demo User
    DEFAULT_INITIAL_CASH: float = Field(default=100000.0, ge=0.0)
    DEMO_USER_EMAIL: str = "demo@stockportfolio.com"
    DEMO_USER_PASSWORD: str = "DemoPass123!"
    DEMO_USER_FULL_NAME: str = "StockPortfolio Demo User"

    # OAuth (mocked in dev)
    GOOGLE_CLIENT_ID: str = "mock-google-client-id"
    FACEBOOK_APP_ID: str = "mock-facebook-app-id"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def tickers_list(self) -> List[str]:
        """Convert comma-separated TICKERS string into an uppercase deduplicated list."""
        seen: set[str] = set()
        result: List[str] = []
        for raw in self.TICKERS.split(","):
            symbol = raw.strip().upper()
            if symbol and symbol not in seen:
                seen.add(symbol)
                result.append(symbol)
        return result

    @property
    def allowed_origins_list(self) -> List[str]:
        """Return clean list of CORS allowed origins."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]


settings = Settings()
