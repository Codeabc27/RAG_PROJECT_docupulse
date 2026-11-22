import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from docupulse.core.database import Base


class QaMessageRecord(Base):
    """Persisted grounded Q&A exchange linked to a document and user.

    WHAT: Maps to the `qa_messages` table, storing the user's question, AI
    answer, verified citations, and retrieved chunk summaries for auditability.
    WHY: Persisting Q&A turns lets users revisit past questions and inspect
    which chunks the RAG pipeline retrieved without re-running Gemini.
    CONNECTION: Written and queried via `QaRepository` (`repositories/qa_repo.py`).
    """

    __tablename__ = "qa_messages"
    __table_args__ = (
        Index("ix_qa_doc_created", "document_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_answer_found: Mapped[bool] = mapped_column(Boolean, nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    citations_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    retrieved_chunks_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    model_used: Mapped[str] = mapped_column(String(100), nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
