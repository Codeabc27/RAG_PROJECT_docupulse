import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from docupulse.core.database import Base


class DocumentChunkRecord(Base):
    """Indexed document chunk with page/section metadata and embedding vector.

    WHAT: Maps to the `document_chunks` table, storing each overlapping text
    chunk alongside its `page_number`, `section_title`, and dense `embedding`.
    WHY: Storing `embedding` as JSON keeps local SQLite and PostgreSQL setups
    portable with zero extra extensions required for small/medium documents.
    `ix_chunks_doc_index` speeds up neighbor chunk expansion (`index - 1`, `+ 1`).
    CONNECTION: Created by `DocumentService.audit_and_index_document()` and
    searched by `ChunkRepository.hybrid_search()`.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (Index("ix_chunks_doc_index", "document_id", "chunk_index"),)

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    section_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
