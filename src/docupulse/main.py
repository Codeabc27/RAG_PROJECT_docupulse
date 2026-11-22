"""FastAPI application factory, lifecycle hooks, middleware, and error handlers.

WHAT: Wires together configuration, logging, AI clients, database startup/shutdown,
CORS, security headers, global exception handlers, and API routers.
CONNECTION: Imported by the root `main.py` (`uvicorn.run("docupulse.main:app", ...)`).
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

# Import all ORM models before `init_db()` runs so `Base.metadata.create_all`
# registers every table in SQLAlchemy's metadata registry.
import docupulse.models.chunk  # noqa: F401
import docupulse.models.document  # noqa: F401
import docupulse.models.qa  # noqa: F401
import docupulse.models.user  # noqa: F401
from docupulse.api.routes import auth, documents, health
from docupulse.core.config import get_settings
from docupulse.core.database import close_db, init_db
from docupulse.core.exceptions import DocuPulseError
from docupulse.core.logging import configure_logging, request_id_ctx
from docupulse.core.rate_limit import SlidingWindowRateLimiter
from docupulse.services.embeddings import GeminiEmbeddingService
from docupulse.services.llm import GeminiAuditService

logger = logging.getLogger("docupulse")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup initialization (AI clients, DB tables) and clean shutdown."""
    settings = get_settings()
    configure_logging(settings.environment)
    logger.info(
        "Starting %s in '%s' environment (model=%s)",
        settings.app_name,
        settings.environment,
        settings.gemini_model,
    )

    # Store single shared instances on `app.state` so HTTP connections and
    # rate-limiter buckets persist across requests.
    app.state.audit_service = GeminiAuditService(settings=settings)
    app.state.embedding_service = GeminiEmbeddingService(settings=settings)
    app.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.rate_limit_requests_per_minute
    )
    await init_db()
    yield
    await close_db()
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Application factory for creating a configured FastAPI instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="Enterprise AI Document Intelligence & Advanced RAG API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Attach a `request_id` for log tracing and add defensive HTTP headers."""
        req_id = request.headers.get("X-Request-ID") or str(uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(DocuPulseError)
    async def domain_exception_handler(
        request: Request, exc: DocuPulseError
    ) -> JSONResponse:
        """Translate domain exceptions into structured JSON error responses."""
        headers = {"Retry-After": "60"} if exc.status_code == 429 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.error_code},
            headers=headers,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """Log unexpected crashes and return a safe 500 without leaking internals."""
        logger.exception(
            "Unhandled error on %s %s",
            request.method,
            request.url.path,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An unexpected internal server error occurred.",
                "error_code": "internal_error",
            },
        )

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    return app


app = create_app()
