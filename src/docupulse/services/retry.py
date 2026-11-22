import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from google.genai import errors

from docupulse.core.exceptions import AIServiceError, AIServiceTimeoutError

T = TypeVar("T")

# HTTP status codes from Google Gemini that are safe to retry after a short delay.
# 429 = rate limit, 5xx = transient server/gateway errors.
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


async def retry_gemini_call(
    operation: Callable[[], Awaitable[T]],
    *,
    timeout_seconds: float,
    max_retries: int,
    logger: logging.Logger,
    service_label: str = "AI service",
) -> T:
    """Execute an async Gemini SDK call with timeout and exponential backoff.

    WHAT: Runs `operation()` under `asyncio.wait_for(..., timeout=timeout_seconds)`
    and retries transient timeouts or 429/5xx `APIError` responses.
    WHY: Both `GeminiAuditService` and `GeminiEmbeddingService` talk to external
    Gemini APIs that can experience brief rate limits or network hiccups.
    Sharing one retry helper avoids duplicating the backoff loop in two files.
    HOW: Waits `1.5 * (2 ** attempt)` seconds between retries (1.5s, 3.0s, ...).
    Raises `AIServiceTimeoutError` or `AIServiceError` once retries are exhausted.
    """
    for attempt in range(max_retries + 1):
        try:
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except TimeoutError as exc:
            if attempt == max_retries:
                logger.error(
                    "%s request timed out after %.1fs (attempt=%d)",
                    service_label,
                    timeout_seconds,
                    attempt + 1,
                )
                raise AIServiceTimeoutError(
                    f"{service_label} request timed out."
                ) from exc

            backoff_seconds = 1.5 * (2**attempt)
            logger.warning(
                "%s timed out after %.1fs. Retrying in %.1fs...",
                service_label,
                timeout_seconds,
                backoff_seconds,
            )
            await asyncio.sleep(backoff_seconds)
        except errors.APIError as exc:
            is_retryable = exc.code in RETRYABLE_STATUS_CODES
            if not is_retryable or attempt == max_retries:
                logger.error(
                    "%s API failure (code=%s, attempt=%d): %s",
                    service_label,
                    exc.code,
                    attempt + 1,
                    exc.message,
                )
                raise AIServiceError(
                    f"Upstream {service_label.lower()} error (status {exc.code})."
                ) from exc

            backoff_seconds = 1.5 * (2**attempt)
            logger.warning(
                "Transient %s error (code=%s). Retrying in %.1fs...",
                service_label,
                exc.code,
                backoff_seconds,
            )
            await asyncio.sleep(backoff_seconds)

    raise AIServiceError(f"{service_label} failed after retries.")
