from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.qa import QaMessageRecord


class QaRepository:
    """Data access operations for persisted document Q&A history."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, record: QaMessageRecord) -> None:
        self._session.add(record)

    async def list_by_document(
        self, document_id: str, owner_id: str
    ) -> list[QaMessageRecord]:
        stmt = (
            select(QaMessageRecord)
            .where(
                QaMessageRecord.document_id == document_id,
                QaMessageRecord.owner_id == owner_id,
            )
            .order_by(QaMessageRecord.created_at)
        )
        return list((await self._session.execute(stmt)).scalars().all())
