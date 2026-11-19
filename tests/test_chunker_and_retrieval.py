from docupulse.schemas.document import DocumentPage
from docupulse.services.chunker import chunk_document_pages
from docupulse.services.llm import verify_quote_in_text


def test_chunk_document_pages_preserves_pages_and_sections() -> None:
    pages = [
        DocumentPage(
            page_number=1,
            text=(
                "# 1. Confidentiality\n\n"
                "Both parties agree to protect confidential information for five years.\n\n"
                "## 1.1 Exceptions\n\n"
                "Publicly available data is excluded from confidentiality obligations."
            ),
        ),
        DocumentPage(
            page_number=2,
            text=(
                "# 2. Termination\n\n"
                "Either party may terminate with 60 days prior written notice."
            ),
        ),
    ]
    chunks = chunk_document_pages(pages, chunk_size_chars=180, overlap_chars=40)

    assert len(chunks) >= 2
    assert chunks[0].page_number == 1
    assert "Confidentiality" in chunks[0].section_title
    assert any(c.page_number == 2 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_verify_quote_in_text_normalizes_whitespace_and_flags_hallucinations() -> None:
    source = "The agreement   automatically renews\nfor successive 12-month terms."
    assert verify_quote_in_text("automatically renews for successive 12-month terms", source)
    assert not verify_quote_in_text("terminated immediately with zero penalty", source)
