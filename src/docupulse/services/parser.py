import asyncio
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from docupulse.core.exceptions import (
    DocumentParseError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from docupulse.core.security import sanitize_document_text, wrap_untrusted_document
from docupulse.schemas.document import DocumentPage, IngestedDocument

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}
_READ_CHUNK_BYTES = 1024 * 1024  # Read uploads in 1 MiB chunks to bound memory usage.
_PDF_MAGIC = b"%PDF-"


async def extract_and_sanitize_upload(
    file: UploadFile,
    max_size_mb: int,
    max_pdf_pages: int = 200,
) -> IngestedDocument:
    """Validate an uploaded file, extract page text, and sanitize it for LLM use.

    WHAT: Checks file extension, enforces max upload size while streaming,
    verifies PDF magic bytes, extracts text page-by-page, and wraps the result
    in `<untrusted_document>` tags.
    WHY: Never trust client-supplied filenames or `Content-Type` headers—an
    attacker could upload a 500 MB file or rename an executable to `.pdf`.
    CONNECTION: First step in `DocumentService.audit_and_index_document()`.
    """
    # Strip any directory path components (e.g., "../../etc/passwd" -> "passwd").
    raw_name = file.filename or "unknown"
    filename = Path(raw_name).name or "unknown"
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaTypeError(
            f"Unsupported file type '{extension}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}"
        )

    raw_bytes = await _read_upload_bounded(file, max_size_mb)
    if not raw_bytes:
        raise DocumentParseError("Uploaded file is empty.")

    if extension == ".pdf":
        # Verify the file actually starts with `%PDF-` instead of trusting the extension.
        if not raw_bytes.lstrip().startswith(_PDF_MAGIC):
            raise DocumentParseError(
                "Invalid PDF signature: file content does not match PDF format."
            )
        # Run synchronous pypdf parsing in a worker thread so the async event loop stays responsive.
        pages = await asyncio.to_thread(_extract_pdf_pages, raw_bytes, max_pdf_pages)
    else:
        raw_text = _extract_plain_text(raw_bytes)
        sanitized_page = sanitize_document_text(raw_text)
        pages = (
            [DocumentPage(page_number=1, text=sanitized_page)]
            if sanitized_page
            else []
        )

    if not pages:
        raise DocumentParseError(
            "No readable text could be extracted from the document."
        )

    combined_text = "\n\n".join(
        f"--- Page {p.page_number} ---\n{p.text}" for p in pages
    )

    return IngestedDocument(
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        page_count=len(pages),
        char_count=len(combined_text),
        pages=pages,
        sanitized_text=combined_text,
        prompt_wrapped_text=wrap_untrusted_document(combined_text, filename),
    )


async def _read_upload_bounded(file: UploadFile, max_size_mb: int) -> bytes:
    """Read an UploadFile in 1 MiB chunks, aborting early if `max_size_mb` is exceeded."""
    max_bytes = max_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total_read = 0

    while chunk := await file.read(_READ_CHUNK_BYTES):
        total_read += len(chunk)
        if total_read > max_bytes:
            raise PayloadTooLargeError(
                f"File exceeds maximum allowed size of {max_size_mb} MB."
            )
        chunks.append(chunk)

    return b"".join(chunks)


def _extract_pdf_pages(raw_bytes: bytes, max_pdf_pages: int) -> list[DocumentPage]:
    """Extract sanitized text per page from PDF bytes (runs in a worker thread)."""
    try:
        reader = PdfReader(BytesIO(raw_bytes))
    except PdfReadError as exc:
        raise DocumentParseError("Corrupted or unreadable PDF file.") from exc

    if reader.is_encrypted:
        raise DocumentParseError(
            "Encrypted or password-protected PDFs are not supported."
        )

    if len(reader.pages) > max_pdf_pages:
        raise PayloadTooLargeError(
            f"PDF has {len(reader.pages)} pages, exceeding the limit of {max_pdf_pages} pages."
        )

    pages: list[DocumentPage] = []
    for index, page in enumerate(reader.pages, start=1):
        extracted = sanitize_document_text(page.extract_text() or "")
        if extracted:
            pages.append(DocumentPage(page_number=index, text=extracted))

    return pages


def _extract_plain_text(raw_bytes: bytes) -> str:
    """Decode UTF-8 text or Markdown files safely."""
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DocumentParseError("Text file must be valid UTF-8 encoded.") from exc
