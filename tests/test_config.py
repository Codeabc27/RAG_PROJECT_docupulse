import pytest
from pydantic import SecretStr, ValidationError

from docupulse.core.config import Settings, get_settings


def test_settings_defaults_and_secret_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-api-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    get_settings.cache_clear()

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.app_name == "DocuPulse"
    assert settings.environment == "development"
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.gemini_timeout_seconds == 60.0
    assert settings.max_upload_size_mb == 10
    assert isinstance(settings.gemini_api_key, SecretStr)
    assert "super-secret-api-key" not in repr(settings)
    assert settings.gemini_api_key.get_secret_value() == "super-secret-api-key"


def test_settings_rejects_invalid_environment_and_production_default_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            gemini_api_key=SecretStr("test-key"),
            environment="invalid-env",
        )

    with pytest.raises(ValidationError):
        Settings(
            gemini_api_key=SecretStr("test-key"),
            environment="production",
        )

    prod_settings = Settings(
        gemini_api_key=SecretStr("test-key"),
        secret_key=SecretStr("a-strong-production-secret"),
        environment="production",
    )
    assert prod_settings.environment == "production"
