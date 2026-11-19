from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "DocuPulse"
    environment: str = Field(
        default="development", pattern="^(development|staging|production)$"
    )

    # Security & Authentication
    secret_key: SecretStr = Field(
        default=SecretStr("dev-only-insecure-secret-change-in-production")
    )
    access_token_expire_minutes: int = Field(default=120, ge=5, le=10080)
    rate_limit_requests_per_minute: int = Field(default=30, ge=1, le=1000)

    # AI / Gemini Configuration
    gemini_api_key: SecretStr
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(default=768, ge=64, le=3072)
    gemini_timeout_seconds: float = Field(default=60.0, ge=1.0, le=300.0)

    # Ingestion & RAG Pipeline
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    max_pdf_pages: int = Field(default=200, ge=1, le=2000)
    chunk_size_chars: int = Field(default=2000, ge=300, le=8000)
    chunk_overlap_chars: int = Field(default=300, ge=0, le=1000)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    direct_audit_char_threshold: int = Field(default=60000, ge=5000, le=200000)

    # Database & CORS
    database_url: str = "sqlite+aiosqlite:///./docupulse.db"
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
        ]
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Reject insecure default secret_key outside local development."""
        if (
            self.environment in {"staging", "production"}
            and self.secret_key.get_secret_value()
            == "dev-only-insecure-secret-change-in-production"
        ):
            raise ValueError(
                "SECRET_KEY must be explicitly set in staging or production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is only read once."""
    return Settings()  # type: ignore[call-arg]
