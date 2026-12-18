# StockPortfolio (`stockportfolio-api`)

A production-oriented FastAPI backend for **stock portfolio management and investment analytics**, featuring JWT authentication, incremental Yahoo Finance market data ingestion, simulated buy/sell transaction tracking, stock watchlists, historical price analysis, and portfolio performance analytics.

---

## Architecture Overview

```mermaid
flowchart TB
    Client["Web / Mobile / CLI Client"]
    subgraph API["StockPortfolio FastAPI Service (Python 3.11+)"]
        MW["RequestContextMiddleware (X-Request-ID + Timing)"]
        EH["Global Exception Handlers"]
        R_AUTH["/api/v1/auth"]
        R_PORT["/api/v1/portfolio"]
        R_TX["/api/v1/transactions"]
        R_STK["/api/v1/stocks"]
        R_WL["/api/v1/watchlists"]
        R_AN["/api/v1/analytics"]
        R_ETL["/api/v1/etl"]
        R_HLT["/healthz & /api/v1/health"]
    end

    subgraph Services["Domain Service Layer"]
        S_AUTH["AuthService (bcrypt + JWT)"]
        S_PORT["PortfolioService"]
        S_TX["TransactionService (BUY/SELL + Avg Cost)"]
        S_STK["StockService (OHLCV + SMAs)"]
        S_WL["WatchlistService"]
        S_AN["AnalyticsService (ROI, Allocation, Drawdown)"]
        S_ETL["ETLService (Async Semaphore + to_thread)"]
    end

    DB[("PostgreSQL 15\n(SQLAlchemy 2.0 + Alembic)")]
    YF["Yahoo Finance (yfinance)\n+ Deterministic Mock Fallback"]

    Client --> MW --> API
    R_AUTH --> S_AUTH
    R_PORT --> S_PORT
    R_TX --> S_TX
    R_STK --> S_STK
    R_WL --> S_WL
    R_AN --> S_AN
    R_ETL --> S_ETL
    R_HLT --> DB

    Services --> DB
    S_ETL --> YF
```

---

## Key Features

- **JWT Authentication & Profiles:** User registration, email/password login, mock social login (`google` / `facebook`), `bcrypt` password hashing, and `/api/v1/auth/me` profile management.
- **Automated Incremental ETL (`yfinance`):** Concurrent per-ticker ingestion using isolated async database sessions, non-blocking `asyncio.to_thread` Yahoo Finance calls, incremental date syncing, and deterministic mock fallback when rate-limited.
- **PostgreSQL + Alembic Migrations:** Async SQLAlchemy 2.0 ORM with Alembic migrations managing `users`, `tickers`, `prices`, `portfolios`, `transactions`, and `watchlists`.
- **Portfolio Management:** Deterministic starter portfolio generation on first login, live market valuation, cost basis, unrealized P&L, portfolio weights, and simulated cash deposits.
- **Simulated Trading (`BUY` / `SELL`):** Atomic order execution against simulated USD cash balances, weighted-average cost tracking, realized P&L computation on sell, and paginated transaction history.
- **Stock Market Data & Technicals:** Searchable tracked stocks, 30-day high/low/average volume, `SMA-7` / `SMA-20`, historical OHLCV bars, period returns, and annualized volatility.
- **Watchlists:** User-scoped watchlists with optional target prices, notes, and live distance-to-target percentages.
- **Investment Analytics:** Portfolio overview, sector and holding allocation breakdowns, and historical portfolio valuation series with cumulative return and max drawdown.
- **Observability:** Structured logging with `X-Request-ID` propagation and consistent JSON error envelopes.

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker and Docker Compose v2
- (Optional for local runs) Python 3.11+

### 1. Clone and Configure Environment

```bash
git clone <repository-url>
cd stockportfolio-api
cp .env.example .env
```

Generate a strong production `SECRET_KEY`:

```bash
openssl rand -hex 32
```

### 2. Start Services

```bash
docker compose up --build
```

The container entrypoint runs `alembic upgrade head`, seeds the demo user (`demo@stockportfolio.com` / `DemoPass123!`), executes startup ETL, and starts Uvicorn on port `8000`.

- **API Base URL:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

---

## Environment Variables

See `.env.example` for all supported variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_NAME` | `StockPortfolio` | Application display name |
| `DATABASE_URL` | `postgresql+asyncpg://stockportfolio:stockportfolio@db:5432/stockportfolio` | Async SQLAlchemy DB URL |
| `SECRET_KEY` | `change-this-stockportfolio-secret-key-in-production` | JWT signing secret |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | JWT expiration window |
| `TICKERS` | `AAPL,GOOGL,MSFT,AMZN,TSLA,META,NVDA,JPM,V,WMT` | Tracked Yahoo Finance symbols |
| `ETL_USE_MOCK_DATA` | `false` | Use deterministic mock prices instead of Yahoo Finance |
| `ETL_LOOKBACK_DAYS` | `90` | Initial historical window in days |
| `ETL_CONCURRENCY` | `3` | Max concurrent ticker fetches |
| `ETL_SCHEDULE_ENABLED` | `false` | Enable periodic background ETL refresh |
| `DEFAULT_INITIAL_CASH` | `100000.0` | Starting simulated USD balance for new users |

---

## API Endpoints (`/api/v1`)

### Health
- `GET /healthz` — Root health check (used by Docker `HEALTHCHECK`)
- `GET /api/v1/health` — Versioned health check

### Authentication
- `POST /api/v1/auth/register` — Register a new user
- `POST /api/v1/auth/login` — Authenticate and receive JWT bearer token
- `POST /api/v1/auth/social?provider=google|facebook` — Mock social login (`{"token": "..."}`)
- `GET /api/v1/auth/me` — Get current user profile
- `PATCH /api/v1/auth/me` — Update current user full name or password

### Portfolio
- `GET /api/v1/portfolio` — Get holdings, cash balance, cost basis, and P&L
- `GET /api/v1/portfolio/summary` — Concise financial summary (unrealized + realized P&L, ROI %)
- `POST /api/v1/portfolio/deposit` — Deposit simulated USD cash

### Transactions (Simulated Trading)
- `POST /api/v1/transactions` — Execute a `BUY` or `SELL` order
- `GET /api/v1/transactions` — List transaction history (filterable by `symbol`, `transaction_type`)
- `GET /api/v1/transactions/{transaction_id}` — Get transaction details

### Stocks & Historical Prices
- `GET /api/v1/stocks` — List/search tracked stocks with latest quotes
- `GET /api/v1/stocks/{symbol}` — Detailed quote, 30-day range, and `SMA-7` / `SMA-20`
- `GET /api/v1/stocks/{symbol}/history` — Historical OHLCV series, return %, and volatility %

### Watchlists
- `GET /api/v1/watchlists` — List watched stocks with live quotes and target distance %
- `POST /api/v1/watchlists` — Add stock to watchlist
- `PATCH /api/v1/watchlists/{symbol}` — Update target price or notes
- `DELETE /api/v1/watchlists/{symbol}` — Remove stock from watchlist

### Analytics
- `GET /api/v1/analytics/overview` — Portfolio value, P&L, concentration, volatility, best/worst performers
- `GET /api/v1/analytics/allocation` — Breakdown by sector and by holding
- `GET /api/v1/analytics/performance` — Historical equity curve, cumulative return %, and max drawdown %

### ETL
- `GET /api/v1/etl/status` — Tracked tickers, price row count, and last sync timestamp
- `POST /api/v1/etl/refresh` — Trigger incremental ETL sync for configured or custom symbols

*(Legacy unversioned `/auth/*` and `/portfolio` paths are preserved for backward compatibility.)*

---

## Database & Migrations (Alembic)

```bash
# Apply migrations
alembic upgrade head

# Create a new migration after model changes
alembic revision --autogenerate -m "describe change"
```

---

## Testing

Tests use `pytest` + `pytest-asyncio` + `httpx.ASGITransport` with an isolated in-memory async SQLite database by default, or PostgreSQL when `TEST_DATABASE_URL` is set.

```bash
# Local virtual environment
pytest --cov=app --cov-report=term-missing

# Inside Docker
docker compose exec api pytest --cov=app --cov-report=term-missing
```

---

## Project Structure

```text
stockportfolio-api/
├── alembic/
│   ├── versions/
│   │   └── 0001_initial_schema.py
│   ├── env.py
│   └── script.py.mako
├── app/
│   ├── api/v1/
│   │   ├── analytics.py
│   │   ├── auth.py
│   │   ├── etl.py
│   │   ├── health.py
│   │   ├── portfolio.py
│   │   ├── stocks.py
│   │   ├── transactions.py
│   │   └── watchlists.py
│   ├── core/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── exceptions.py
│   │   ├── logging.py
│   │   └── middleware.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── models.py
│   ├── schemas/
│   │   └── ...
│   └── services/
│       ├── analytics.py
│       ├── auth.py
│       ├── etl.py
│       ├── market_helpers.py
│       ├── portfolio.py
│       ├── stocks.py
│       ├── transaction.py
│       └── watchlist.py
├── scripts/
│   ├── init_demo_user.py
│   └── setup.sh
├── tests/
│   ├── conftest.py
│   ├── test_analytics.py
│   ├── test_auth.py
│   ├── test_etl.py
│   ├── test_health.py
│   ├── test_portfolio.py
│   ├── test_stocks.py
│   ├── test_transactions.py
│   └── test_watchlists.py
├── alembic.ini
├── curl_examples.md
├── docker-compose.yml
├── Dockerfile
├── IMPLEMENTATION_PLAN.md
├── main.py
├── Makefile
├── PROJECT_BRIEF.md
├── pyproject.toml
├── pytest.ini
├── requirements.txt
└── setup.sh
```
