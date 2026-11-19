from pydantic import BaseModel, Field


class DocumentPage(BaseModel):
    """Single extracted page from an uploaded document."""

    page_number: int = Field(ge=1)
    text: str


class DocumentChunkInput(BaseModel):
    """Chunk produced by the page- and section-aware chunker."""

    chunk_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_title: str = ""
    content: str
    token_estimate: int = Field(ge=1)


class IngestedDocument(BaseModel):
    """Validated and sanitized document ready for chunking, embedding, and auditing."""

    filename: str
    content_type: str
    page_count: int = Field(ge=1)
    char_count: int = Field(ge=1)
    pages: list[DocumentPage]
    sanitized_text: str
    prompt_wrapped_text: str
