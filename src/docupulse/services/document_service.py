from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.core.config import Settings
from docupulse.core.exceptions import DocumentNotFoundError
from docupulse.models.chunk import DocumentChunkRecord
from docupulse.models.document import DocumentRecord
from docupulse.models.qa import QaMessageRecord
from docupulse.repositories.chunk_repo import ChunkRepository
from docupulse.repositories.document_repo import DocumentRepository
from docupulse.repositories.qa_repo import QaRepository
from docupulse.schemas.audit import (
    AuditAnalysisResponse,
    DocumentListItem,
    DocumentQuestionResponse,
    GroundedAnswer,
    PaginatedDocumentList,
    RagCitation,
    RetrievedChunkSummary,
    StoredDocumentResponse,
    TokenUsageMetrics,
)
from docupulse.services.chunker import chunk_document_pages
from docupulse.services.embeddings import EmbeddingProvider
from docupulse.services.llm import GeminiAuditService
from docupulse.services.parser import extract_and_sanitize_upload
from docupulse.services.retrieval import HybridRetrievalService


class DocumentService:
    """Application service orchestrating document ingestion, RAG indexing, auditing, and Q&A.

    WHAT: Coordinates parsing, chunking, embedding, Gemini auditing, hybrid
    retrieval, Markdown/JSON export, and tenant-isolated database persistence.
    WHY: Keeping orchestration here keeps FastAPI route handlers (`api/routes/documents.py`)
    thin and easy to understand.
    CONNECTION: Instantiated per request by `get_document_service()` in `api/dependencies.py`.
    """

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        audit_service: GeminiAuditService,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        self._audit = audit_service
        self._embeddings = embedding_provider
        self._doc_repo = DocumentRepository(session)
        self._chunk_repo = ChunkRepository(session)
        self._qa_repo = QaRepository(session)

    async def _get_owned_document(
        self, document_id: str, owner_id: str
    ) -> DocumentRecord:
        """Fetch a document owned by `owner_id` or raise `DocumentNotFoundError`."""
        record = await self._doc_repo.get_by_id_and_owner(document_id, owner_id)
        if record is None:
            raise DocumentNotFoundError(f"Document '{document_id}' not found.")
        return record

    @staticmethod
    def build_export_filename(original_filename: str, extension: str) -> str:
        """Build a clean download filename (e.g., `contract.pdf` -> `contract_audit.md`)."""
        stem = original_filename.rsplit(".", 1)[0]
        return f"{stem}_audit.{extension}"

    async def audit_and_index_document(
        self, file: UploadFile, owner_id: str
    ) -> AuditAnalysisResponse:
        """Ingest, chunk, embed, audit, and persist a document in one transaction.

        HOW: Runs all expensive steps (parsing, chunking, embeddings, Gemini audit)
        before writing to the database. Both the `DocumentRecord` and all
        `DocumentChunkRecord` rows are committed together atomically so a failed
        AI call never leaves half-indexed data in the database.
        """
        ingested = await extract_and_sanitize_upload(
            file=file,
            max_size_mb=self._settings.max_upload_size_mb,
            max_pdf_pages=self._settings.max_pdf_pages,
        )
        chunks = chunk_document_pages(
            pages=ingested.pages,
            chunk_size_chars=self._settings.chunk_size_chars,
            overlap_chars=self._settings.chunk_overlap_chars,
        )
        vectors = await self._embeddings.embed_texts([c.content for c in chunks])
        analysis = await self._audit.analyze_document(ingested, chunks=chunks)

        document_id = str(uuid4())
        response = analysis.model_copy(
            update={"document_id": document_id, "chunk_count": len(chunks)}
        )
        high_risk_count = sum(
            1 for flag in response.report.risk_flags if flag.severity == "high"
        )

        self._doc_repo.add(
            DocumentRecord(
                id=document_id,
                owner_id=owner_id,
                filename=ingested.filename,
                document_type=response.report.document_type,
                page_count=ingested.page_count,
                char_count=ingested.char_count,
                chunk_count=len(chunks),
                high_risk_count=high_risk_count,
                is_truncated=False,
                sanitized_text=ingested.sanitized_text,
                audit_report_json=response.model_dump_json(),
                model_used=response.usage.model,
                total_tokens=response.usage.total_tokens,
                latency_ms=response.usage.latency_ms,
            )
        )
        self._chunk_repo.add_all(
            [
                DocumentChunkRecord(
                    id=str(uuid4()),
                    document_id=document_id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    content=chunk.content,
                    token_estimate=chunk.token_estimate,
                    embedding=vec,
                )
                for chunk, vec in zip(chunks, vectors, strict=True)
            ]
        )
        await self._session.commit()
        return response

    async def get_document(
        self, document_id: str, owner_id: str
    ) -> StoredDocumentResponse:
        """Retrieve a saved document audit owned by `owner_id`."""
        record = await self._get_owned_document(document_id, owner_id)
        analysis = AuditAnalysisResponse.model_validate_json(record.audit_report_json)
        stored_data = analysis.model_dump()
        stored_data.update(
            document_id=record.id,
            chunk_count=record.chunk_count,
            created_at=record.created_at,
        )
        return StoredDocumentResponse.model_validate(stored_data)

    async def list_documents(
        self,
        owner_id: str,
        skip: int = 0,
        limit: int = 20,
        search_query: str | None = None,
        document_type: str | None = None,
    ) -> PaginatedDocumentList:
        """List a user's audited documents with optional search and pagination."""
        total, records = await self._doc_repo.list_by_owner(
            owner_id=owner_id,
            skip=skip,
            limit=limit,
            search_query=search_query,
            document_type=document_type,
        )
        return PaginatedDocumentList(
            total=total,
            skip=skip,
            limit=limit,
            items=[
                DocumentListItem(
                    document_id=rec.id,
                    filename=rec.filename,
                    document_type=rec.document_type,
                    page_count=rec.page_count,
                    char_count=rec.char_count,
                    chunk_count=rec.chunk_count,
                    high_risk_count=rec.high_risk_count,
                    model_used=rec.model_used,
                    total_tokens=rec.total_tokens,
                    created_at=rec.created_at,
                )
                for rec in records
            ],
        )

    async def ask_rag_question(
        self, document_id: str, owner_id: str, question: str
    ) -> DocumentQuestionResponse:
        """Run hybrid RAG retrieval + Gemini Q&A and persist the exchange."""
        record = await self._get_owned_document(document_id, owner_id)

        retriever = HybridRetrievalService(self._chunk_repo, self._embeddings)
        retrieved = await retriever.retrieve(
            document_id=record.id,
            question=question,
            top_k=self._settings.rag_top_k,
            expand_neighbors=True,
        )

        qa_response = await self._audit.answer_rag_question(
            document_id=record.id,
            filename=record.filename,
            prompt_context=retrieved.prompt_context,
            expanded_chunks=retrieved.expanded_chunks,
            retrieved_summaries=retrieved.summaries,
            question=question,
        )

        qa_id = str(uuid4())
        qa_record = QaMessageRecord(
            id=qa_id,
            document_id=record.id,
            owner_id=owner_id,
            question=question,
            answer=qa_response.result.answer,
            is_answer_found=qa_response.result.is_answer_found,
            confidence=qa_response.result.confidence,
            citations_json=[c.model_dump() for c in qa_response.verified_citations],
            retrieved_chunks_json=[
                s.model_dump() for s in qa_response.retrieved_chunks
            ],
            model_used=qa_response.usage.model,
            total_tokens=qa_response.usage.total_tokens,
            latency_ms=qa_response.usage.latency_ms,
        )
        self._qa_repo.add(qa_record)
        await self._session.commit()
        await self._session.refresh(qa_record)

        return qa_response.model_copy(
            update={"qa_id": qa_id, "created_at": qa_record.created_at}
        )

    async def get_qa_history(
        self, document_id: str, owner_id: str
    ) -> list[DocumentQuestionResponse]:
        """Return all saved Q&A exchanges for a document owned by `owner_id`."""
        record = await self._get_owned_document(document_id, owner_id)
        rows = await self._qa_repo.list_by_document(document_id, owner_id)

        return [
            DocumentQuestionResponse(
                qa_id=row.id,
                document_id=row.document_id,
                filename=record.filename,
                question=row.question,
                result=GroundedAnswer(
                    answer=row.answer,
                    is_answer_found=row.is_answer_found,
                    citations=[str(c.get("quote", "")) for c in row.citations_json],
                    confidence=row.confidence,  # type: ignore[arg-type]
                ),
                verified_citations=[
                    RagCitation.model_validate(c) for c in row.citations_json
                ],
                retrieved_chunks=[
                    RetrievedChunkSummary.model_validate(s)
                    for s in row.retrieved_chunks_json
                ],
                usage=TokenUsageMetrics(
                    model=row.model_used,
                    prompt_tokens=0,
                    candidates_tokens=0,
                    total_tokens=row.total_tokens,
                    latency_ms=row.latency_ms,
                ),
                created_at=row.created_at,
            )
            for row in rows
        ]

    async def export_document_markdown(
        self, document_id: str, owner_id: str
    ) -> tuple[str, str]:
        """Render a stored audit report as a downloadable Markdown string."""
        doc = await self.get_document(document_id, owner_id)
        lines = [
            f"# DocuPulse Audit Report: {doc.filename}",
            "",
            f"- **Document Type:** {doc.report.document_type}",
            f"- **Pages:** {doc.page_count} | **Chunks Indexed:** {doc.chunk_count}",
            f"- **Model:** {doc.usage.model} | **Tokens:** {doc.usage.total_tokens}",
            f"- **Audited At:** {doc.created_at.isoformat()}",
            "",
            "## Executive Summary",
            doc.report.executive_summary,
            "",
            "## Risk Flags",
        ]
        if doc.report.risk_flags:
            for rf in doc.report.risk_flags:
                status_tag = "Verified" if rf.verified else "Unverified"
                lines.append(
                    f"- **[{rf.severity.upper()}] {rf.category}** ({status_tag}): {rf.description}"
                )
                if rf.quote:
                    lines.append(f'  > "{rf.quote}"')
        else:
            lines.append("- No specific risks were flagged.")

        lines.extend(["", "## Key Obligations"])
        lines.extend(
            [f"- {item}" for item in doc.report.key_obligations]
            or ["- None identified."]
        )
        lines.extend(["", "## Missing Clauses"])
        lines.extend(
            [f"- {item}" for item in doc.report.missing_clauses]
            or ["- None identified."]
        )
        safe_name = self.build_export_filename(doc.filename, "md")
        return safe_name, "\n".join(lines)

    async def delete_document(self, document_id: str, owner_id: str) -> None:
        """Delete a document (and cascade-delete its chunks and Q&A history)."""
        record = await self._get_owned_document(document_id, owner_id)
        await self._doc_repo.delete(record)
        await self._session.commit()
