"""HTTP route handlers for document auditing, history, RAG Q&A, and export.

WHAT: Exposes the `/api/v1/documents/*` endpoints.
WHY: Routes stay thin—they validate HTTP inputs, enforce authentication and
rate limits via `Depends(...)`, and delegate all business logic to `DocumentService`.
CONNECTION: Registered in `src/docupulse/main.py` under `/api/v1`.
"""

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import Response

from docupulse.api.dependencies import (
    enforce_ai_rate_limit,
    get_current_user,
    get_document_service,
)
from docupulse.models.user import UserRecord
from docupulse.schemas.audit import (
    AuditAnalysisResponse,
    DocumentQuestionRequest,
    DocumentQuestionResponse,
    PaginatedDocumentList,
    StoredDocumentResponse,
)
from docupulse.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/audit",
    response_model=AuditAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def audit_document(
    file: UploadFile = File(
        ..., description="PDF, Markdown (.md), or plain text (.txt) file"
    ),
    current_user: UserRecord = Depends(enforce_ai_rate_limit),
    service: DocumentService = Depends(get_document_service),
) -> AuditAnalysisResponse:
    """Ingest, chunk, embed, audit, and persist an uploaded document."""
    return await service.audit_and_index_document(
        file=file, owner_id=current_user.id
    )


@router.get("", response_model=PaginatedDocumentList)
async def list_documents(
    skip: int = Query(default=0, ge=0, description="Number of records to skip"),
    limit: int = Query(default=20, ge=1, le=100, description="Max records to return"),
    q: str | None = Query(
        default=None, max_length=120, description="Search filename or type"
    ),
    document_type: str | None = Query(default=None, max_length=120),
    current_user: UserRecord = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> PaginatedDocumentList:
    """List the authenticated user's audited documents ordered newest-first."""
    return await service.list_documents(
        owner_id=current_user.id,
        skip=skip,
        limit=limit,
        search_query=q,
        document_type=document_type,
    )


@router.get("/{document_id}", response_model=StoredDocumentResponse)
async def get_document_audit(
    document_id: str,
    current_user: UserRecord = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> StoredDocumentResponse:
    """Retrieve a previously saved document audit owned by the current user."""
    return await service.get_document(document_id, owner_id=current_user.id)


@router.get("/{document_id}/qa", response_model=list[DocumentQuestionResponse])
async def get_document_qa_history(
    document_id: str,
    current_user: UserRecord = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> list[DocumentQuestionResponse]:
    """Retrieve persisted RAG Q&A history for a document."""
    return await service.get_qa_history(document_id, owner_id=current_user.id)


@router.post("/{document_id}/ask", response_model=DocumentQuestionResponse)
async def ask_document_question(
    document_id: str,
    payload: DocumentQuestionRequest,
    current_user: UserRecord = Depends(enforce_ai_rate_limit),
    service: DocumentService = Depends(get_document_service),
) -> DocumentQuestionResponse:
    """Answer a question using hybrid RAG retrieval over the stored document."""
    return await service.ask_rag_question(
        document_id=document_id,
        owner_id=current_user.id,
        question=payload.question,
    )


@router.get("/{document_id}/export")
async def export_document_report(
    document_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    current_user: UserRecord = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> Response:
    """Export an audit report as a downloadable Markdown or JSON file."""
    if format == "json":
        doc = await service.get_document(document_id, owner_id=current_user.id)
        safe_name = DocumentService.build_export_filename(doc.filename, "json")
        return Response(
            content=doc.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
        )

    safe_name, md_content = await service.export_document_markdown(
        document_id, owner_id=current_user.id
    )
    return Response(
        content=md_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    current_user: UserRecord = Depends(get_current_user),
    service: DocumentService = Depends(get_document_service),
) -> Response:
    """Permanently delete a stored document, its chunks, and Q&A history."""
    await service.delete_document(document_id, owner_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)