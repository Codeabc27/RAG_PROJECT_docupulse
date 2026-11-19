class DocuPulseError(Exception):
    """Base domain exception for DocuPulse."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code


class UnsupportedMediaTypeError(DocuPulseError):
    """Raised when an uploaded file type is not supported."""

    status_code = 415
    error_code = "unsupported_media_type"


class PayloadTooLargeError(DocuPulseError):
    """Raised when an uploaded file exceeds size limits."""

    status_code = 413
    error_code = "payload_too_large"


class DocumentParseError(DocuPulseError):
    """Raised when an uploaded document is empty, corrupted, or unreadable."""

    status_code = 400
    error_code = "document_parse_error"


class DocumentNotFoundError(DocuPulseError):
    """Raised when a requested document does not exist."""

    status_code = 404
    error_code = "document_not_found"


class AuthenticationError(DocuPulseError):
    """Raised when authentication credentials are missing or invalid."""

    status_code = 401
    error_code = "authentication_failed"


class AuthorizationError(DocuPulseError):
    """Raised when an authenticated user lacks permission for a resource."""

    status_code = 403
    error_code = "forbidden"


class ConflictError(DocuPulseError):
    """Raised when creating a duplicate unique resource."""

    status_code = 409
    error_code = "conflict"


class RateLimitExceededError(DocuPulseError):
    """Raised when a client exceeds allowed request rate."""

    status_code = 429
    error_code = "rate_limit_exceeded"


class AIServiceError(DocuPulseError):
    """Raised when the upstream AI provider fails or returns invalid output."""

    status_code = 502
    error_code = "ai_service_error"


class AIServiceTimeoutError(DocuPulseError):
    """Raised when the upstream AI provider times out."""

    status_code = 504
    error_code = "ai_service_timeout"
