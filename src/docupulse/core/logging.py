import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime

# ContextVar stores the active HTTP request's correlation ID safely across async tasks.
# Every log emitted during that request automatically inherits the same `request_id`.
request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Inject the current `request_id` into every LogRecord for dev formatting."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class JsonLogFormatter(logging.Formatter):
    """Structured JSON log formatter with `request_id` correlation.

    WHY: Cloud log aggregators (Datadog, CloudWatch, GCP Logging) parse JSON
    lines automatically so you can filter all logs belonging to one request ID.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_ctx.get(),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(environment: str = "development") -> None:
    """Configure root logging (JSON in staging/production, readable text in dev).

    CONNECTION: Called once at application startup inside `lifespan()` in `main.py`.
    """
    root = logging.getLogger()
    root.handlers.clear()

    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())

    if environment in {"staging", "production"}:
        handler.setFormatter(JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | req=%(request_id)s | %(message)s"
            )
        )

    root.addHandler(handler)
    root.setLevel(logging.INFO)
