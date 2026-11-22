from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.user import UserRecord


class UserRepository:
    """Data access layer for user account queries and creation.

    WHAT: Encapsulates all SQLAlchemy queries on the `users` table.
    WHY: Keeping SQL out of route handlers makes routes easy to read and
    centralizes email normalization (`lower().strip()`).
    CONNECTION: Called by `api/routes/auth.py` and `api/dependencies.py`.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: str) -> UserRecord | None:
        """Fetch a user by primary key UUID, or return `None` if not found."""
        return await self._session.get(UserRecord, user_id)

    async def get_by_email(self, email: str) -> UserRecord | None:
        """Fetch a user by normalized (lowercase, trimmed) email address."""
        normalized_email = email.lower().strip()
        stmt = select(UserRecord).where(UserRecord.email == normalized_email)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        email: str,
        full_name: str,
        hashed_password: str,
    ) -> UserRecord:
        """Insert a new user row and flush so its generated `id` is populated."""
        user = UserRecord(
            email=email.lower().strip(),
            full_name=full_name.strip(),
            hashed_password=hashed_password,
        )
        self._session.add(user)
        await self._session.flush()
        return user
