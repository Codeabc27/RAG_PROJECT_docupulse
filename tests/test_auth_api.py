from collections.abc import AsyncIterator

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from docupulse.core.config import Settings, get_settings
from docupulse.core.database import Base, get_db_session
from docupulse.main import create_app


def _make_client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(
        gemini_api_key=SecretStr("test-key"),
        secret_key=SecretStr("test-jwt-secret"),
    )
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db
    return TestClient(app, raise_server_exceptions=False)


def test_register_login_me_and_reject_unauthenticated() -> None:
    with _make_client() as client:
        unauth = client.get("/api/v1/documents")
        assert unauth.status_code == 401

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "full_name": "Alice Smith",
                "password": "StrongPassword123",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        assert reg.json()["user"]["email"] == "alice@example.com"

        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "full_name": "Alice Duplicate",
                "password": "StrongPassword123",
            },
        )
        assert dup.status_code == 409

        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        good_login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "StrongPassword123"},
        )
        assert good_login.status_code == 200

        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me.status_code == 200
        assert me.json()["full_name"] == "Alice Smith"
