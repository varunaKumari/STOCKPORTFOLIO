#!/bin/bash

# StockPortfolio (stockportfolio-api) Setup Script
set -e

echo "StockPortfolio (stockportfolio-api) Setup"
echo "=========================================="
echo ""

if [ ! -f .env.example ]; then
    echo "Error: .env.example not found!"
    exit 1
fi

if [ ! -f .env ]; then
    echo "Creating .env file from .env.example..."
    cp .env.example .env

    if command -v openssl &> /dev/null; then
        SECRET_KEY=$(openssl rand -hex 32)
        if [[ "$OSTYPE" == "darwin"* ]]; then
            sed -i '' "s/change-this-stockportfolio-secret-key-in-production/$SECRET_KEY/" .env
        else
            sed -i "s/change-this-stockportfolio-secret-key-in-production/$SECRET_KEY/" .env
        fi
        echo "Generated secure SECRET_KEY"
    else
        echo "Warning: openssl not found. Please update SECRET_KEY in .env manually."
    fi
else
    echo ".env file already exists"
    if grep -q "change-this-stockportfolio-secret-key-in-production" .env; then
        echo "Warning: Using default SECRET_KEY. Generate one with: openssl rand -hex 32"
    fi
fi

if ! command -v docker &> /dev/null; then
    echo "Error: Docker not found. Please install Docker first."
    exit 1
fi

if ! docker compose version &> /dev/null; then
    echo "Error: Docker Compose v2 not found. Please install Docker Compose first."
    exit 1
fi

echo "Building StockPortfolio Docker containers..."
docker compose build

echo ""
echo "Setup complete!"
echo "Start services with: docker compose up"
echo "API URL:  http://localhost:8000"
echo "Docs URL: http://localhost:8000/docs"
echo ""
echo "Demo credentials:"
echo "  Email:    demo@stockportfolio.com"
echo "  Password: DemoPass123!"
