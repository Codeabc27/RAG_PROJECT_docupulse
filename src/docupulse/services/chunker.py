"""Page- and section-aware document chunker for RAG indexing.

WHAT: Splits extracted `DocumentPage` objects into overlapping `DocumentChunkInput`
blocks while preserving `page_number` and the most recent `section_title`.
WHY: LLMs and embedding models work best on focused passages (~500 tokens).
Keeping overlap between consecutive chunks prevents sentences or legal clauses
from being cut in half at chunk boundaries.
CONNECTION: Called by `DocumentService.audit_and_index_document()` after
`services/parser.py` and before `services/embeddings.py`.
"""

import re

from docupulse.schemas.document import DocumentChunkInput, DocumentPage

# Matches Markdown headings (`# Title`), numbered clauses (`1.2 Payment`),
# or short ALL-CAPS section headers (`TERMINATION AND RENEWAL`).
_HEADING_RE = re.compile(
    r"^(?:#{1,6}\s+.+|(?:\d+(?:\.\d+)*\.?\s+)[A-Z][^\n]{2,80}|[A-Z][A-Z0-9\s,&-]{4,60})$"
)


def _estimate_tokens(text: str) -> int:
    """Fast heuristic token count (~4 characters per token in English)."""
    return max(1, len(text) // 4)


def _detect_heading(paragraph: str) -> str | None:
    """Return a cleaned section title if the paragraph starts with a heading."""
    stripped = paragraph.strip()
    if not stripped:
        return None
    first_line = stripped.splitlines()[0].strip()
    if first_line and len(first_line) <= 100 and _HEADING_RE.match(first_line):
        return first_line.lstrip("#").strip()
    return None


def _split_long_block(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split an oversized paragraph on sentence or word boundaries with overlap.

    HOW: Scans forward up to `max_chars`, then looks backward for a sentence end
    (`". "`) or word boundary (`" "`) so we don't slice words in half. Advances
    the next window by `end - step_back` to preserve context overlap.
    """
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    start = 0
    step_back = min(overlap_chars, max_chars // 3)

    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            split_at = text.rfind(". ", start + max_chars // 2, end)
            if split_at == -1:
                split_at = text.rfind(" ", start + max_chars // 2, end)
            if split_at != -1:
                end = split_at + 1

        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)

        if end >= len(text):
            break
        start = max(start + 1, end - step_back)

    return pieces


def _make_chunk(
    chunk_index: int,
    page_number: int,
    section_title: str,
    content: str,
) -> DocumentChunkInput:
    """Build a `DocumentChunkInput` with an estimated token count."""
    return DocumentChunkInput(
        chunk_index=chunk_index,
        page_number=page_number,
        section_title=section_title,
        content=content,
        token_estimate=_estimate_tokens(content),
    )


def _next_buffer_with_overlap(
    previous_buffer: str,
    next_block: str,
    chunk_size_chars: int,
    overlap_chars: int,
) -> str:
    """Carry over the trailing `overlap_chars` of `previous_buffer` into the next chunk."""
    if overlap_chars <= 0 or len(previous_buffer) <= overlap_chars:
        return next_block

    overlap_tail = previous_buffer[-overlap_chars:].strip()
    if not overlap_tail:
        return next_block

    combined = f"{overlap_tail}\n\n{next_block}".strip()
    return combined if len(combined) <= chunk_size_chars else next_block


def chunk_document_pages(
    pages: list[DocumentPage],
    chunk_size_chars: int = 2000,
    overlap_chars: int = 300,
) -> list[DocumentChunkInput]:
    """Split document pages into overlapping, section-aware chunks."""
    chunks: list[DocumentChunkInput] = []
    current_section = ""
    chunk_index = 0

    for page in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page.text) if p.strip()]
        buffer = ""
        page_section = current_section

        for para in paragraphs:
            heading = _detect_heading(para)
            if heading:
                current_section = heading
                if not page_section:
                    page_section = heading

            for sub_block in _split_long_block(para, chunk_size_chars, overlap_chars):
                candidate = f"{buffer}\n\n{sub_block}".strip() if buffer else sub_block
                if len(candidate) <= chunk_size_chars:
                    buffer = candidate
                    continue

                # Flush the full buffer before starting the next chunk with overlap.
                if buffer:
                    chunks.append(
                        _make_chunk(chunk_index, page.page_number, page_section, buffer)
                    )
                    chunk_index += 1
                    buffer = _next_buffer_with_overlap(
                        buffer, sub_block, chunk_size_chars, overlap_chars
                    )
                else:
                    buffer = sub_block

                page_section = current_section

        # Flush any remaining text at the end of the page.
        if buffer:
            chunks.append(
                _make_chunk(chunk_index, page.page_number, page_section, buffer)
            )
            chunk_index += 1

    return chunks
