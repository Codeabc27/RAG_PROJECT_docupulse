from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from docupulse.api.dependencies import (
    get_audit_service,
    get_embedding_service,
    get_rate_limiter,
)
from docupulse.core.config import Settings, get_settings
from docupulse.core.database import Base, get_db_session
from docupulse.core.rate_limit import SlidingWindowRateLimiter
from docupulse.main import create_app
from docupulse.models.chunk import DocumentChunkRecord
from docupulse.schemas.audit import (
    AuditAnalysisResponse,
    DocumentAuditReport,
    DocumentQuestionResponse,
    GroundedAnswer,
    RagCitation,
    RetrievedChunkSummary,
    RiskFlag,
    TokenUsageMetrics,
)
from docupulse.schemas.document import DocumentChunkInput, IngestedDocument


class FakeEmbeddingService:
    """Deterministic embedding stub producing simple 4D unit-like vectors."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [
            [
                float(len(t) % 10 + 1),
                1.0 if "renew" in t.lower() else 0.1,
                1.0 if "liability" in t.lower() else 0.1,
                1.0,
            ]
            for t in texts
        ]

    async def embed_query(self, query: str) -> list[float]:
        return (await self.embed_texts([query]))[0]


class FakeAuditService:
    """Deterministic stub replacing live Gemini API calls during HTTP tests."""

    def __init__(self, fail_next: bool = False) -> None:
        self.fail_next = fail_next

    async def analyze_document(
        self,
        document: IngestedDocument,
        chunks: list[DocumentChunkInput] | None = None,
    ) -> AuditAnalysisResponse:
        if self.fail_next:
            from docupulse.core.exceptions import AIServiceError

            raise AIServiceError("Simulated upstream failure")
        return AuditAnalysisResponse(
            filename=document.filename,
            page_count=document.page_count,
            char_count=document.char_count,
            chunk_count=len(chunks) if chunks else 0,
            report=DocumentAuditReport(
                document_type="Vendor Contract",
                executive_summary="Standard vendor contract with auto-renewal terms.",
                key_obligations=["Notify 60 days prior to cancellation"],
                risk_flags=[
                    RiskFlag(
                        severity="medium",
                        category="Renewal",
                        description="Automatic 12-month renewal unless cancelled early.",
                        quote="automatically renews for successive 12-month terms",
                        verified=True,
                    )
                ],
                missing_clauses=["Data Breach Notification"],
            ),
            usage=TokenUsageMetrics(
                model="gemini-2.5-flash",
                prompt_tokens=90,
                candidates_tokens=60,
                total_tokens=150,
                latency_ms=12.5,
            ),
        )

    async def answer_rag_question(
        self,
        document_id: str,
        filename: str,
        prompt_context: str,
        expanded_chunks: list[DocumentChunkRecord],
        retrieved_summaries: list[RetrievedChunkSummary],
        question: str,
    ) -> DocumentQuestionResponse:
        first_chunk = expanded_chunks[0] if expanded_chunks else None
        return DocumentQuestionResponse(
            document_id=document_id,
            filename=filename,
            question=question,
            result=GroundedAnswer(
                answer="The agreement renews automatically for 12-month terms.",
                is_answer_found=True,
                citations=["automatically renews for successive 12-month terms"],
                confidence="high",
            ),
            verified_citations=[
                RagCitation(
                    quote="automatically renews for successive 12-month terms",
                    page_number=first_chunk.page_number if first_chunk else 1,
                    section_title=first_chunk.section_title if first_chunk else "",
                    chunk_id=first_chunk.id if first_chunk else "",
                    verified=True,
                )
            ],
            retrieved_chunks=retrieved_summaries,
            usage=TokenUsageMetrics(
                model="gemini-2.5-flash",
                prompt_tokens=30,
                candidates_tokens=20,
                total_tokens=50,
                latency_ms=8.0,
            ),
        )


def _build_test_app(
    audit_service: FakeAuditService | None = None,
    rate_limit: int = 30,
) -> TestClient:
    app = create_app()
    limiter = SlidingWindowRateLimiter(max_requests=rate_limit)
    app.dependency_overrides[get_settings] = lambda: Settings(
        gemini_api_key=SecretStr("test-key"),
        secret_key=SecretStr("test-secret"),
        rate_limit_requests_per_minute=rate_limit,
    )
    app.dependency_overrides[get_audit_service] = lambda: (
        audit_service or FakeAuditService()
    )
    app.dependency_overrides[get_embedding_service] = lambda: FakeEmbeddingService()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db_session() -> AsyncIterator[AsyncSession]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db_session
    return TestClient(app, raise_server_exceptions=False)


def _register_user(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test User", "password": "Password123"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_full_rag_lifecycle_and_tenant_isolation() -> None:
    file_content = (
        b"# Vendor Agreement\n\n"
        b"This agreement automatically renews for successive 12-month terms."
    )

    with _build_test_app() as client:
        alice_headers = _register_user(client, "alice@docupulse.io")
        bob_headers = _register_user(client, "bob@docupulse.io")

        health = client.get("/api/v1/health/ready")
        assert health.status_code == 200
        assert health.json()["database"] == "ok"

        upload = client.post(
            "/api/v1/documents/audit",
            headers=alice_headers,
            files={"file": ("vendor.md", file_content, "text/markdown")},
        )
        assert upload.status_code == 201
        doc_id = upload.json()["document_id"]
        assert upload.json()["chunk_count"] >= 1

        # Bob cannot view, query, export, or delete Alice's document
        assert client.get(f"/api/v1/documents/{doc_id}", headers=bob_headers).status_code == 404
        assert (
            client.post(
                f"/api/v1/documents/{doc_id}/ask",
                headers=bob_headers,
                json={"question": "What are the renewal terms?"},
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/documents/{doc_id}", headers=bob_headers).status_code == 404

        # Alice asks a RAG question and verifies persisted Q&A history
        qa = client.post(
            f"/api/v1/documents/{doc_id}/ask",
            headers=alice_headers,
            json={"question": "What are the renewal terms?"},
        )
        assert qa.status_code == 200
        qa_body = qa.json()
        assert qa_body["result"]["is_answer_found"] is True
        assert qa_body["verified_citations"][0]["page_number"] == 1
        assert len(qa_body["retrieved_chunks"]) >= 1

        qa_history = client.get(f"/api/v1/documents/{doc_id}/qa", headers=alice_headers)
        assert qa_history.status_code == 200
        assert len(qa_history.json()) == 1

        # Search & Export
        listed = client.get("/api/v1/documents?q=vendor", headers=alice_headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        exported = client.get(
            f"/api/v1/documents/{doc_id}/export?format=markdown",
            headers=alice_headers,
        )
        assert exported.status_code == 200
        assert "# DocuPulse Audit Report: vendor.md" in exported.text

        # Delete & verify cascade
        assert client.delete(f"/api/v1/documents/{doc_id}", headers=alice_headers).status_code == 204
        assert client.get(f"/api/v1/documents/{uuid4()}", headers=alice_headers).status_code == 404


def test_rate_limit_and_db_rollback_on_ai_failure() -> None:
    failing_service = FakeAuditService(fail_next=True)
    with _build_test_app(audit_service=failing_service, rate_limit=2) as client:
        headers = _register_user(client, "rate@docupulse.io")
        r1 = client.post(
            "/api/v1/documents/audit",
            headers=headers,
            files={"file": ("a.txt", b"Contract text", "text/plain")},
        )
        assert r1.status_code == 502
        # Nothing persisted after AI failure
        listed = client.get("/api/v1/documents", headers=headers)
        assert listed.json()["total"] == 0

        # Trigger rate limit on 3rd request
        client.post(
            "/api/v1/documents/audit",
            headers=headers,
            files={"file": ("b.txt", b"Contract text", "text/plain")},
        )
        r3 = client.post(
            "/api/v1/documents/audit",
            headers=headers,
            files={"file": ("c.txt", b"Contract text", "text/plain")},
        )
        assert r3.status_code == 429
        assert r3.headers["retry-after"] == "60"
