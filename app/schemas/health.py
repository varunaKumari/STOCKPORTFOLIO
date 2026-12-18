from pydantic import BaseModel


class HealthResponse(BaseModel):
    ok: bool
    service: str = "StockPortfolio"
    version: str = "2.0.0"
    database: str = "connected"
