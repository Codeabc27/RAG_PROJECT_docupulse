from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from docupulse.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an async SQLAlchemy engine and session factory."""
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite:
        engine = create_async_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False},
        )
    else:
        engine = create_async_engine(
            database_url,
            echo=False,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
        )
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, session_factory


@lru_cache
def _get_default_db() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Lazily create the default engine/sessionmaker so imports do not require .env."""
    return create_engine_and_sessionmaker(get_settings().database_url)


async def init_db(engine: AsyncEngine | None = None) -> None:
    """Ensure tables exist in dev/test environments (production uses Alembic)."""
    target_engine = engine or _get_default_db()[0]
    async with target_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db(engine: AsyncEngine | None = None) -> None:
    """Dispose database connection pool on application shutdown."""
    if engine is not None:
        await engine.dispose()
        return
    if _get_default_db.cache_info().currsize > 0:
        default_engine, _ = _get_default_db()
        await default_engine.dispose()
        _get_default_db.cache_clear()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield an isolated AsyncSession per HTTP request with rollback on error."""
    _, session_factory = _get_default_db()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
