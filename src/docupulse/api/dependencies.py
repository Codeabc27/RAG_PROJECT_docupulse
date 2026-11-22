"""FastAPI dependency-injection providers for DocuPulse.

WHAT: Supplies authenticated users, rate limiters, AI services, and
`DocumentService` instances to route handlers via `Depends(...)`.
WHY: Centralizing dependencies makes routes clean and lets automated tests
swap out AI services or databases with `app.dependency_overrides[...]`.
CONNECTION: Used by `api/routes/auth.py` and `api/routes/documents.py`.
"""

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

# auto_error=False lets us raise our own AuthenticationError instead of FastAPI's
# default 403 so every auth failure returns a consistent 401 JSON payload.
_bearer_scheme = HTTPBearer(auto_error=False)


def get_audit_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> GeminiAuditService:
    """Return the app-scoped `GeminiAuditService` (lazily created if missing)."""
    service = getattr(request.app.state, "audit_service", None)
    if service is None:
        service = GeminiAuditService(settings=settings)
        request.app.state.audit_service = service
    return service  # type: ignore[no-any-return]


def get_embedding_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> EmbeddingProvider:
    """Return the app-scoped `EmbeddingProvider` (lazily created if missing)."""
    service = getattr(request.app.state, "embedding_service", None)
    if service is None:
        service = GeminiEmbeddingService(settings=settings)
        request.app.state.embedding_service = service
    return service  # type: ignore[no-any-return]


def get_rate_limiter(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SlidingWindowRateLimiter:
    """Return the app-scoped sliding-window rate limiter."""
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
    """Validate the Bearer JWT and return the active `UserRecord` from the DB."""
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
    """Authenticate the user and enforce per-user rate limits on AI endpoints."""
    limiter.check(f"user:{current_user.id}")
    return current_user


def get_document_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    audit_service: GeminiAuditService = Depends(get_audit_service),
    embedding_service: EmbeddingProvider = Depends(get_embedding_service),
) -> DocumentService:
    """Provide a request-scoped `DocumentService` bound to the current DB session."""
    return DocumentService(
        session=session,
        settings=settings,
        audit_service=audit_service,
        embedding_provider=embedding_service,
    )
