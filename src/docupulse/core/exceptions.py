"""Domain-specific exception hierarchy for DocuPulse.

WHAT: Defines business and validation errors (e.g., `DocumentNotFoundError`,
`AuthenticationError`, `AIServiceTimeoutError`) with HTTP status codes and
machine-readable `error_code` strings.
WHY: Services and repositories should not depend on FastAPI's `HTTPException`.
Raising domain exceptions keeps business logic framework-independent and easy
to unit test.
CONNECTION: Caught globally by `domain_exception_handler` in `src/docupulse/main.py`,
which converts each exception into a consistent JSON error response.
"""


class DocuPulseError(Exception):
    """Base domain exception for all expected application errors."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code


class UnsupportedMediaTypeError(DocuPulseError):
    """Raised when an uploaded file extension is not PDF, MD, or TXT."""

    status_code = 415
    error_code = "unsupported_media_type"


class PayloadTooLargeError(DocuPulseError):
    """Raised when an uploaded file exceeds size or PDF page-count limits."""

    status_code = 413
    error_code = "payload_too_large"


class DocumentParseError(DocuPulseError):
    """Raised when an uploaded document is empty, corrupted, encrypted, or unreadable."""

    status_code = 400
    error_code = "document_parse_error"


class DocumentNotFoundError(DocuPulseError):
    """Raised when a document does not exist or belongs to another user."""

    status_code = 404
    error_code = "document_not_found"


class AuthenticationError(DocuPulseError):
    """Raised when login credentials or JWT bearer tokens are missing or invalid."""

    status_code = 401
    error_code = "authentication_failed"


class AuthorizationError(DocuPulseError):
    """Raised when an authenticated user lacks permission for a resource."""

    status_code = 403
    error_code = "forbidden"


class ConflictError(DocuPulseError):
    """Raised when attempting to create a duplicate unique resource (e.g., email)."""

    status_code = 409
    error_code = "conflict"


class RateLimitExceededError(DocuPulseError):
    """Raised when a user exceeds the allowed AI request rate per minute."""

    status_code = 429
    error_code = "rate_limit_exceeded"


class AIServiceError(DocuPulseError):
    """Raised when the upstream Gemini API fails or returns invalid JSON."""

    status_code = 502
    error_code = "ai_service_error"


class AIServiceTimeoutError(DocuPulseError):
    """Raised when the upstream Gemini API does not respond before the timeout."""

    status_code = 504
    error_code = "ai_service_timeout"
