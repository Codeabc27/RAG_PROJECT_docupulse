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
    """Base class for all SQLAlchemy ORM models.

    CONNECTION: All table models in `src/docupulse/models/` inherit from `Base`
    so SQLAlchemy and Alembic (`alembic/env.py`) can discover every table.
    """


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an async SQLAlchemy engine and session factory for the given DB URL.

    HOW: Uses different engine options for SQLite vs. client-server databases
    like PostgreSQL:
    - SQLite runs in-process and needs `check_same_thread=False` for async usage.
    - PostgreSQL uses a connection pool (`pool_size`, `pool_pre_ping`) to reuse
      connections safely across concurrent requests.
    """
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

    # expire_on_commit=False lets us read model attributes after `await session.commit()`
    # without triggering an implicit lazy-load (which raises errors in async SQLAlchemy).
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, session_factory


@lru_cache
def _get_default_db() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Lazily create and cache the default engine and session factory.

    WHY: Deferring engine creation until first use allows modules to be imported
    in tests without requiring a `.env` file or live database at import time.
    """
    return create_engine_and_sessionmaker(get_settings().database_url)


async def init_db(engine: AsyncEngine | None = None) -> None:
    """Ensure database tables exist during local development or tests.

    Note: Production deployments should run Alembic migrations (`alembic upgrade head`)
    rather than relying on `create_all`.
    """
    target_engine = engine or _get_default_db()[0]
    async with target_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db(engine: AsyncEngine | None = None) -> None:
    """Dispose the database connection pool cleanly when the app shuts down."""
    if engine is not None:
        await engine.dispose()
        return

    if _get_default_db.cache_info().currsize > 0:
        default_engine, _ = _get_default_db()
        await default_engine.dispose()
        _get_default_db.cache_clear()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield an isolated AsyncSession per HTTP request, rolling back on error.

    CONNECTION: Used as a FastAPI `Depends(get_db_session)` dependency in route
    handlers and `api/dependencies.py`.
    """
    _, session_factory = _get_default_db()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
