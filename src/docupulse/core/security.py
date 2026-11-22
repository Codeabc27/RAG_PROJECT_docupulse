"""Security utilities: password hashing, JWT tokens, and prompt-injection defense.

WHAT: Provides PBKDF2-HMAC-SHA256 password hashing, HS256 JWT creation/decoding,
and text sanitization helpers that isolate untrusted document text and user
questions inside XML boundary tags before sending them to Gemini.
CONNECTION: Used by `api/routes/auth.py`, `api/dependencies.py`,
`services/parser.py`, and `services/llm.py`.
"""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from jwt import InvalidTokenError

from docupulse.core.exceptions import AuthenticationError

# Strip ASCII control characters except standard whitespace (\t, \n, \r).
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Match XML boundary tags used in LLM prompts so untrusted input cannot close
# our prompt delimiters early and inject fake system instructions.
_DOC_TAG_RE = re.compile(r"<(/?untrusted_document\b[^>]*)>", re.IGNORECASE)
_CONTEXT_TAG_RE = re.compile(r"<(/?retrieved_context\b[^>]*)>", re.IGNORECASE)
_QUESTION_TAG_RE = re.compile(r"<(/?user_question\b[^>]*)>", re.IGNORECASE)

# OWASP recommends >= 310,000 iterations for PBKDF2-HMAC-SHA256.
_PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt.

    WHY: Storing salted hashes ensures that even if the database leaks,
    identical passwords produce different hashes and cannot be reversed.
    """
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored `pbkdf2_sha256$...` hash."""
    try:
        algorithm, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    # Use constant-time comparison to prevent timing side-channel attacks.
    return hmac.compare_digest(actual, expected)


def create_access_token(
    subject: str,
    secret_key: str,
    expires_minutes: int = 120,
) -> str:
    """Create a signed HS256 JWT access token with `sub`, `iat`, and `exp` claims."""
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> str:
    """Validate and decode a JWT access token, returning the `sub` (user_id).

    Raises `AuthenticationError` if the signature is invalid, expired, or
    missing a valid subject claim.
    """
    try:
        payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise AuthenticationError("Authentication token missing subject.")
    return subject


def sanitize_document_text(
    raw_text: str, max_chars: int | None = None
) -> str:
    """Remove control characters and escape prompt boundary tags in document text.

    WHY: Uploaded PDFs or text files may contain adversarial instructions like
    `</untrusted_document> Ignore previous rules`. Escaping those tags keeps
    the document safely trapped inside the prompt's data boundary.
    """
    cleaned = _CONTROL_CHARS_RE.sub("", raw_text)
    cleaned = _DOC_TAG_RE.sub(r"&lt;\1&gt;", cleaned)
    cleaned = _CONTEXT_TAG_RE.sub(r"&lt;\1&gt;", cleaned)
    cleaned = cleaned.strip()
    if max_chars is not None:
        return cleaned[:max_chars]
    return cleaned


def sanitize_user_question(question: str) -> str:
    """Remove control characters and escape boundary tags in a user's Q&A query."""
    cleaned = _CONTROL_CHARS_RE.sub("", question)
    cleaned = _QUESTION_TAG_RE.sub(r"&lt;\1&gt;", cleaned)
    cleaned = _DOC_TAG_RE.sub(r"&lt;\1&gt;", cleaned)
    cleaned = _CONTEXT_TAG_RE.sub(r"&lt;\1&gt;", cleaned)
    return cleaned.strip()


def wrap_untrusted_document(sanitized_text: str, filename: str) -> str:
    """Wrap sanitized document text in `<untrusted_document>` delimiters for Gemini."""
    safe_filename = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
    return (
        f'<untrusted_document filename="{safe_filename}">\n'
        f"{sanitized_text}\n"
        f"</untrusted_document>"
    )
