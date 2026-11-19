import re

from docupulse.schemas.document import DocumentChunkInput, DocumentPage

_HEADING_RE = re.compile(
    r"^(?:#{1,6}\s+.+|(?:\d+(?:\.\d+)*\.?\s+)[A-Z][^\n]{2,80}|[A-Z][A-Z0-9\s,&-]{4,60})$"
)


def _estimate_tokens(text: str) -> int:
    """Fast heuristic token count (~4 chars/token)."""
    return max(1, len(text) // 4)


def _detect_heading(paragraph: str) -> str | None:
    first_line = paragraph.strip().splitlines()[0].strip() if paragraph.strip() else ""
    if first_line and len(first_line) <= 100 and _HEADING_RE.match(first_line):
        return first_line.lstrip("#").strip()
    return None


def _split_long_block(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split an oversized paragraph on sentence or word boundaries with overlap."""
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    start = 0
    step_back = min(overlap_chars, max_chars // 3)
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            # Prefer breaking on sentence or whitespace boundary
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
                else:
                    if buffer:
                        chunks.append(
                            DocumentChunkInput(
                                chunk_index=chunk_index,
                                page_number=page.page_number,
                                section_title=page_section,
                                content=buffer,
                                token_estimate=_estimate_tokens(buffer),
                            )
                        )
                        chunk_index += 1
                        overlap_tail = (
                            buffer[-overlap_chars:].strip()
                            if overlap_chars > 0 and len(buffer) > overlap_chars
                            else ""
                        )
                        buffer = (
                            f"{overlap_tail}\n\n{sub_block}".strip()
                            if overlap_tail
                            else sub_block
                        )
                        if len(buffer) > chunk_size_chars:
                            buffer = sub_block
                    else:
                        buffer = sub_block
                    page_section = current_section

        if buffer:
            chunks.append(
                DocumentChunkInput(
                    chunk_index=chunk_index,
                    page_number=page.page_number,
                    section_title=page_section,
                    content=buffer,
                    token_estimate=_estimate_tokens(buffer),
                )
            )
            chunk_index += 1

    return chunks
