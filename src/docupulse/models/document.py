import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from docupulse.core.database import Base


class DocumentRecord(Base):
    """Persisted document metadata, ownership, and structured audit report.

    WHAT: Maps to the `documents` table. Stores the sanitized document text,
    the full JSON audit report, and summary metrics (page/chunk/risk counts)
    for fast history listing without parsing JSON on every list query.
    WHY: `ondelete="CASCADE"` on `owner_id` ensures deleting a user removes all
    of their documents, and composite index `ix_documents_owner_created_id`
    keeps paginated history queries fast.
    CONNECTION: Managed by `DocumentRepository` (`repositories/document_repo.py`)
    and parent to `DocumentChunkRecord` and `QaMessageRecord`.
    """

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_owner_created_id", "owner_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(
        String(120), default="Unknown", index=True, nullable=False
    )
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    high_risk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sanitized_text: Mapped[str] = mapped_column(Text, nullable=False)
    audit_report_json: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str] = mapped_column(String(100), nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
