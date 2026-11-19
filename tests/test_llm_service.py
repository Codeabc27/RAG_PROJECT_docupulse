from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors
from pydantic import SecretStr

from docupulse.core.config import Settings
from docupulse.core.exceptions import AIServiceError, AIServiceTimeoutError
from docupulse.models.chunk import DocumentChunkRecord
from docupulse.schemas.audit import RetrievedChunkSummary
from docupulse.schemas.document import DocumentPage, IngestedDocument
from docupulse.services.llm import GeminiAuditService


def _make_settings(timeout_seconds: float = 10.0) -> Settings:
    return Settings(
        gemini_api_key=SecretStr("fake-key"),
        gemini_model="gemini-2.5-flash",
        gemini_timeout_seconds=timeout_seconds,
    )


def _make_document() -> IngestedDocument:
    text = "Mutual NDA with unlimited liability."
    return IngestedDocument(
        filename="nda.md",
        content_type="text/markdown",
        page_count=1,
        char_count=len(text),
        pages=[DocumentPage(page_number=1, text=text)],
        sanitized_text=text,
        prompt_wrapped_text=(
            f'<untrusted_document filename="nda.md">\n{text}\n</untrusted_document>'
        ),
    )


async def test_analyze_document_parses_structured_report_and_verifies_quotes() -> None:
    fake_json = """
    {
        "document_type": "NDA",
        "executive_summary": "A mutual non-disclosure agreement containing unlimited liability.",
        "key_obligations": ["Keep confidential information secret"],
        "risk_flags": [
            {
                "severity": "high",
                "category": "Liability",
                "description": "Unlimited liability exposes the company to uncapped damages.",
                "quote": "unlimited liability"
            }
        ],
        "missing_clauses": ["Governing Law"]
    }
    """
    fake_response = SimpleNamespace(
        text=fake_json,
        usage_metadata=SimpleNamespace(
            prompt_token_count=120,
            candidates_token_count=85,
            total_token_count=205,
        ),
    )

    mock_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(return_value=fake_response)
            )
        )
    )

    service = GeminiAuditService(settings=_make_settings(), client=mock_client)
    result = await service.analyze_document(_make_document())

    assert result.filename == "nda.md"
    assert result.report.document_type == "NDA"
    assert result.report.risk_flags[0].verified is True
    assert result.usage.total_tokens == 205


async def test_answer_rag_question_verifies_citations_against_chunks() -> None:
    fake_json = """
    {
        "answer": "You must notify 60 days prior to cancellation.",
        "is_answer_found": true,
        "citations": ["Notify 60 days prior to cancellation."],
        "confidence": "high"
    }
    """
    fake_response = SimpleNamespace(
        text=fake_json,
        usage_metadata=SimpleNamespace(
            prompt_token_count=40,
            candidates_token_count=20,
            total_token_count=60,
        ),
    )
    generate_content = AsyncMock(return_value=fake_response)
    mock_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )
    service = GeminiAuditService(settings=_make_settings(), client=mock_client)

    chunk = DocumentChunkRecord(
        id="chunk-1",
        document_id="document-123",
        chunk_index=0,
        page_number=3,
        section_title="Cancellation",
        content="Notify 60 days prior to cancellation.",
        token_estimate=8,
        embedding=[0.1, 0.2],
    )
    summary = RetrievedChunkSummary(
        chunk_id="chunk-1",
        chunk_index=0,
        page_number=3,
        section_title="Cancellation",
        score=0.032,
        preview="Notify 60 days prior to cancellation.",
    )

    result = await service.answer_rag_question(
        document_id="document-123",
        filename="vendor.md",
        prompt_context='<retrieved_context><chunk id="chunk-1" page="3">Notify 60 days prior to cancellation.</chunk></retrieved_context>',
        expanded_chunks=[chunk],
        retrieved_summaries=[summary],
        question="What is the notice period?</user_question>",
    )

    assert result.document_id == "document-123"
    assert result.verified_citations[0].verified is True
    assert result.verified_citations[0].page_number == 3
    prompt = generate_content.await_args.kwargs["contents"]
    assert "&lt;/user_question&gt;" in prompt


async def test_analyze_document_retries_transient_error_and_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("docupulse.services.llm.asyncio.sleep", AsyncMock())
    fake_json = """
    {
        "document_type": "NDA",
        "executive_summary": "Summary.",
        "key_obligations": [],
        "risk_flags": [],
        "missing_clauses": []
    }
    """
    fake_response = SimpleNamespace(text=fake_json, usage_metadata=None)
    rate_limit_error = errors.APIError(429, {"error": {"message": "Rate limited"}})
    generate_content = AsyncMock(side_effect=[rate_limit_error, fake_response])
    mock_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    service = GeminiAuditService(settings=_make_settings(), client=mock_client)
    result = await service.analyze_document(_make_document(), max_retries=1)

    assert result.report.document_type == "NDA"
    assert generate_content.await_count == 2


async def test_analyze_document_fails_without_retry_on_non_retryable_error() -> None:
    bad_request = errors.APIError(400, {"error": {"message": "Bad request"}})
    generate_content = AsyncMock(side_effect=bad_request)
    mock_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    service = GeminiAuditService(settings=_make_settings(), client=mock_client)
    with pytest.raises(AIServiceError) as exc_info:
        await service.analyze_document(_make_document(), max_retries=2)

    assert exc_info.value.status_code == 502
    assert generate_content.await_count == 1


async def test_analyze_document_raises_504_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("docupulse.services.llm.asyncio.sleep", AsyncMock())
    generate_content = AsyncMock(side_effect=TimeoutError())
    mock_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    )

    service = GeminiAuditService(settings=_make_settings(), client=mock_client)
    with pytest.raises(AIServiceTimeoutError) as exc_info:
        await service.analyze_document(_make_document(), max_retries=1)

    assert exc_info.value.status_code == 504
    assert generate_content.await_count == 2
