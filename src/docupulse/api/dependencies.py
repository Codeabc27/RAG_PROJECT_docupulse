from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.core.config import Settings, get_settings
from docupulse.core.database import get_db_session
from docupulse.core.exceptions import AuthenticationError
from docupulse.core.rate_limit import SlidingWindowRateLimiter
from docupulse.core.security import decode_access_token
from docupulse.models.user import UserRecord
from docupulse.repositories.user_repo import UserRepository
from docupulse.services.document_service import DocumentService
from docupulse.services.embeddings import EmbeddingProvider, GeminiEmbeddingService
from docupulse.services.llm import GeminiAuditService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_audit_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> GeminiAuditService:
    """Return app-scoped GeminiAuditService (lazily initialized if needed)."""
    service = getattr(request.app.state, "audit_service", None)
    if service is None:
        service = GeminiAuditService(settings=settings)
        request.app.state.audit_service = service
    return service  # type: ignore[no-any-return]


def get_embedding_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> EmbeddingProvider:
    """Return app-scoped EmbeddingProvider."""
    service = getattr(request.app.state, "embedding_service", None)
    if service is None:
        service = GeminiEmbeddingService(settings=settings)
        request.app.state.embedding_service = service
    return service  # type: ignore[no-any-return]


def get_rate_limiter(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SlidingWindowRateLimiter:
    """Return app-scoped sliding-window rate limiter."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = SlidingWindowRateLimiter(
            max_requests=settings.rate_limit_requests_per_minute
        )
        request.app.state.rate_limiter = limiter
    return limiter  # type: ignore[no-any-return]


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> UserRecord:
    """Validate Bearer JWT and return the active UserRecord."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Authentication credentials were not provided.")

    user_id = decode_access_token(
        credentials.credentials, settings.secret_key.get_secret_value()
    )
    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account not found or inactive.")
    return user


def enforce_ai_rate_limit(
    current_user: UserRecord = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> UserRecord:
    """Enforce per-user rate limit on expensive AI endpoints."""
    limiter.check(f"user:{current_user.id}")
    return current_user


def get_document_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    audit_service: GeminiAuditService = Depends(get_audit_service),
    embedding_service: EmbeddingProvider = Depends(get_embedding_service),
) -> DocumentService:
    """Provide a request-scoped DocumentService."""
    return DocumentService(
        session=session,
        settings=settings,
        audit_service=audit_service,
        embedding_provider=embedding_service,
    )
