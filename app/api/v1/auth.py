import logging
from typing import Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.models import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    SocialAuthRequest,
    SocialAuthResponse,
    UserProfileUpdate,
    UserResponse,
)
from app.services.auth import AuthService

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Verify JWT bearer token and return the authenticated active user."""
    auth_service = AuthService(db)
    user = await auth_service.verify_token(credentials.credentials)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Register a new StockPortfolio user account."""
    auth_service = AuthService(db)
    user = await auth_service.create_user(
        email=request.email,
        password=request.password,
        full_name=request.full_name,
    )
    logger.info("Registered new user: %s", user.email)
    return user


@router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate with email and password and receive a JWT access token."""
    logger.info("Login attempt for user: %s", request.email)
    auth_service = AuthService(db)
    user = await auth_service.authenticate_user(request.email, request.password)

    if not user:
        logger.warning("Failed login attempt for: %s", request.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = auth_service.create_access_token(user.id, user.email)
    logger.info("Successful login for user: %s", user.email)
    return LoginResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/social", response_model=SocialAuthResponse)
async def social_login(
    provider: str = Query(..., description="OAuth provider: 'google' or 'facebook'"),
    payload: Optional[SocialAuthRequest] = Body(default=None),
    token: Optional[str] = Query(default=None, description="Legacy query token parameter"),
    db: AsyncSession = Depends(get_db),
):
    """Mock social authentication supporting Google and Facebook providers."""
    normalized_provider = provider.strip().lower()
    if normalized_provider not in {"google", "facebook"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid provider. Must be 'google' or 'facebook'",
        )

    provided_token = (payload.token if payload else None) or token
    if not provided_token or not provided_token.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Social authentication token is required",
        )

    auth_service = AuthService(db)
    mock_email = f"demo-{normalized_provider}@stockportfolio.com"

    user = await auth_service.get_user_by_email(mock_email)
    if not user:
        user = await auth_service.create_user(
            email=mock_email,
            password=f"SocialMock!{normalized_provider}123",
            full_name=f"Demo {normalized_provider.title()} User",
        )
        logger.info("Created new user via %s: %s", normalized_provider, mock_email)

    access_token = auth_service.create_access_token(user.id, user.email)
    logger.info("Successful %s login for: %s", normalized_provider, mock_email)
    return SocialAuthResponse(
        access_token=access_token,
        provider=normalized_provider,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update authenticated user's full name or password."""
    auth_service = AuthService(db)
    return await auth_service.update_user_profile(
        user=current_user,
        full_name=payload.full_name,
        password=payload.password,
    )
