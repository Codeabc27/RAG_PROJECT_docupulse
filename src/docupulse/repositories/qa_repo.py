from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.qa import QaMessageRecord


class QaRepository:
    """Data access layer for persisted document Q&A history.

    WHAT: Saves new Q&A exchanges and lists past exchanges for a document
    in chronological order (`created_at`).
    WHY: Enforces both `document_id` and `owner_id` filtering so Q&A history
    remains strictly tenant-isolated.
    CONNECTION: Used by `DocumentService.ask_rag_question()` and `get_qa_history()`.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, record: QaMessageRecord) -> None:
        """Stage a new `QaMessageRecord` in the current session."""
        self._session.add(record)

    async def list_by_document(
        self, document_id: str, owner_id: str
    ) -> list[QaMessageRecord]:
        """Return all Q&A messages for a document owned by `owner_id`, oldest first."""
        stmt = (
            select(QaMessageRecord)
            .where(
                QaMessageRecord.document_id == document_id,
                QaMessageRecord.owner_id == owner_id,
            )
            .order_by(QaMessageRecord.created_at)
        )
        return list((await self._session.execute(stmt)).scalars().all())
