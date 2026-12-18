.PHONY: help build up down logs test test-cov migrate revision demo shell

help:
	@echo "StockPortfolio (stockportfolio-api) — Available Commands"
	@echo "  make build      - Build Docker containers"
	@echo "  make up         - Start PostgreSQL and StockPortfolio API"
	@echo "  make down       - Stop Docker containers"
	@echo "  make logs       - Tail container logs"
	@echo "  make test       - Run pytest test suite"
	@echo "  make test-cov   - Run pytest with HTML coverage report"
	@echo "  make migrate    - Run Alembic migrations inside API container"
	@echo "  make demo       - Initialize StockPortfolio demo user"
	@echo "  make shell      - Open PostgreSQL psql shell"

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

test:
	pytest

test-cov:
	pytest --cov=app --cov-report=term-missing --cov-report=html

migrate:
	docker compose exec api alembic upgrade head

revision:
	docker compose exec api alembic revision --autogenerate -m "$(m)"

demo:
	docker compose exec api python -m scripts.init_demo_user

shell:
	docker compose exec db psql -U stockportfolio -d stockportfolio
