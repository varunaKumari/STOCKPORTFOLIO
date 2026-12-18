import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError
from app.models.models import User

logger = logging.getLogger(__name__)


class AuthService:
    """Service layer for user registration, password hashing, and JWT auth."""

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a plaintext password using bcrypt."""
        password_bytes = password.encode("utf-8")[:72]
        salt = bcrypt.gensalt(rounds=12)
        return bcrypt.hashpw(password_bytes, salt).decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a plaintext password against a stored bcrypt hash."""
        try:
            password_bytes = plain_password.encode("utf-8")[:72]
            return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
        except (ValueError, TypeError):
            return False

    @staticmethod
    def create_access_token(
        user_id: int,
        email: str,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create a signed JWT access token."""
        now = datetime.now(timezone.utc)
        expire = now + (
            expires_delta
            if expires_delta is not None
            else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        )
        to_encode = {
            "sub": str(user_id),
            "email": email,
            "type": "access",
            "iat": now,
            "exp": expire,
        }
        return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    async def verify_token(self, token: str) -> Optional[User]:
        """Decode and validate JWT access token, returning active User or None."""
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM],
            )
            token_type = payload.get("type")
            if token_type is not None and token_type != "access":
                return None

            raw_sub = payload.get("sub")
            if raw_sub is None:
                return None
            user_id = int(raw_sub)
        except (JWTError, ValueError, TypeError) as exc:
            logger.warning("JWT verification failed: %s", exc)
            return None

        result = await self.db.execute(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Fetch user by normalized lowercase email."""
        normalized = email.strip().lower()
        result = await self.db.execute(select(User).where(User.email == normalized))
        return result.scalar_one_or_none()

    async def authenticate_user(self, email: str, password: str) -> Optional[User]:
        """Authenticate an active user with email and password."""
        user = await self.get_user_by_email(email)
        if not user or not user.is_active:
            return None
        if not self.verify_password(password, user.hashed_password):
            return None
        return user

    async def create_user(
        self,
        email: str,
        password: str,
        full_name: Optional[str] = None,
        cash_balance: Optional[float] = None,
    ) -> User:
        """Create a new user account, raising ConflictError if email already exists."""
        normalized = email.strip().lower()
        existing = await self.get_user_by_email(normalized)
        if existing:
            raise ConflictError(f"Email '{normalized}' is already registered")

        user = User(
            email=normalized,
            hashed_password=self.hash_password(password),
            full_name=full_name.strip() if full_name else None,
            cash_balance=(
                cash_balance if cash_balance is not None else settings.DEFAULT_INITIAL_CASH
            ),
        )
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_user_profile(
        self,
        user: User,
        full_name: Optional[str] = None,
        password: Optional[str] = None,
    ) -> User:
        """Update authenticated user's profile fields."""
        if full_name is not None:
            user.full_name = full_name.strip() or None
        if password is not None:
            user.hashed_password = self.hash_password(password)

        await self.db.commit()
        await self.db.refresh(user)
        return user
