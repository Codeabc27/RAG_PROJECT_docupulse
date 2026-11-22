from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.api.dependencies import get_current_user
from docupulse.core.config import Settings, get_settings
from docupulse.core.database import get_db_session
from docupulse.core.exceptions import AuthenticationError, ConflictError
from docupulse.core.security import create_access_token, hash_password, verify_password
from docupulse.models.user import UserRecord
from docupulse.repositories.user_repo import UserRepository
from docupulse.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserProfile,
    UserRegisterRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_profile(user: UserRecord) -> UserProfile:
    """Convert an internal `UserRecord` ORM row into a safe public `UserProfile`."""
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        created_at=user.created_at,
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: UserRegisterRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Register a new user account and return a signed JWT access token."""
    repo = UserRepository(session)

    # Prevent duplicate accounts for the same email address.
    existing = await repo.get_by_email(payload.email)
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    user = await repo.create(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
    )
    await session.commit()
    await session.refresh(user)

    token = create_access_token(
        subject=user.id,
        secret_key=settings.secret_key.get_secret_value(),
        expires_minutes=settings.access_token_expire_minutes,
    )
    return TokenResponse(access_token=token, user=_to_profile(user))


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: UserLoginRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Authenticate with email and password and return a signed JWT access token."""
    repo = UserRepository(session)
    user = await repo.get_by_email(payload.email)

    # Return the same generic error whether email or password is wrong to avoid
    # leaking which emails are registered.
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Invalid email or password.")

    token = create_access_token(
        subject=user.id,
        secret_key=settings.secret_key.get_secret_value(),
        expires_minutes=settings.access_token_expire_minutes,
    )
    return TokenResponse(access_token=token, user=_to_profile(user))


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: UserRecord = Depends(get_current_user)) -> UserProfile:
    """Return the currently authenticated user's profile."""
    return _to_profile(current_user)
