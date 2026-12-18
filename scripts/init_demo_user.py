"""
Script to create the StockPortfolio demo user for local development and testing.
Run with: docker compose exec api python -m scripts.init_demo_user
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services.auth import AuthService


async def create_demo_user() -> None:
    """Create the StockPortfolio demo user if it does not already exist."""
    demo_email = settings.DEMO_USER_EMAIL
    demo_password = settings.DEMO_USER_PASSWORD
    demo_full_name = settings.DEMO_USER_FULL_NAME

    async with AsyncSessionLocal() as db:
        auth_service = AuthService(db)

        existing_user = await auth_service.get_user_by_email(demo_email)
        if existing_user:
            print("StockPortfolio demo user already exists!")
            print(f"   Email: {demo_email}")
            print(f"   User ID: {existing_user.id}")
            return

        try:
            user = await auth_service.create_user(
                email=demo_email,
                password=demo_password,
                full_name=demo_full_name,
            )
            print("StockPortfolio demo user created successfully!")
            print(f"   Email: {user.email}")
            print(f"   Password: {demo_password}")
            print(f"   User ID: {user.id}")
            print("\nYou can now log in at http://localhost:8000/api/v1/auth/login")
        except Exception as exc:
            print("Failed to create StockPortfolio demo user!")
            print(f"Error: {exc}")
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(create_demo_user())
