from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.document import DocumentRecord


class DocumentRepository:
    """Data access operations for tenant-scoped audited documents."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, record: DocumentRecord) -> None:
        self._session.add(record)

    async def get_by_id_and_owner(
        self, document_id: str, owner_id: str
    ) -> DocumentRecord | None:
        stmt = select(DocumentRecord).where(
            DocumentRecord.id == document_id,
            DocumentRecord.owner_id == owner_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_owner(
        self,
        owner_id: str,
        skip: int = 0,
        limit: int = 20,
        search_query: str | None = None,
        document_type: str | None = None,
    ) -> tuple[int, list[DocumentRecord]]:
        filters = [DocumentRecord.owner_id == owner_id]
        if search_query:
            pattern = f"%{search_query.strip()}%"
            filters.append(
                or_(
                    DocumentRecord.filename.ilike(pattern),
                    DocumentRecord.document_type.ilike(pattern),
                )
            )
        if document_type:
            filters.append(
                DocumentRecord.document_type.ilike(document_type.strip())
            )

        total_stmt = (
            select(func.count()).select_from(DocumentRecord).where(*filters)
        )
        total = (await self._session.execute(total_stmt)).scalar_one()

        items_stmt = (
            select(DocumentRecord)
            .where(*filters)
            .order_by(desc(DocumentRecord.created_at), desc(DocumentRecord.id))
            .offset(skip)
            .limit(limit)
        )
        records = list((await self._session.execute(items_stmt)).scalars().all())
        return total, records

    async def delete(self, record: DocumentRecord) -> None:
        await self._session.delete(record)
