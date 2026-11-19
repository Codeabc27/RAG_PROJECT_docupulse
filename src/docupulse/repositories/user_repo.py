from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.user import UserRecord


class UserRepository:
    """Data access operations for user accounts."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: str) -> UserRecord | None:
        return await self._session.get(UserRecord, user_id)

    async def get_by_email(self, email: str) -> UserRecord | None:
        stmt = select(UserRecord).where(UserRecord.email == email.lower().strip())
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        email: str,
        full_name: str,
        hashed_password: str,
    ) -> UserRecord:
        user = UserRecord(
            email=email.lower().strip(),
            full_name=full_name.strip(),
            hashed_password=hashed_password,
        )
        self._session.add(user)
        await self._session.flush()
        return user
