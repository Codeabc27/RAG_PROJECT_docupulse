"""Automated RAG retrieval evaluation harness (Recall@K & MRR).

Run locally with:
    uv run python -m tests.eval.run_rag_eval
"""

import asyncio
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from docupulse.core.database import Base
from docupulse.models.chunk import DocumentChunkRecord
from docupulse.models.document import DocumentRecord
from docupulse.models.user import UserRecord
from docupulse.repositories.chunk_repo import ChunkRepository
from docupulse.schemas.document import DocumentPage
from docupulse.services.chunker import chunk_document_pages

SAMPLE_PAGES = [
    DocumentPage(
        page_number=1,
        text="# 1. Scope of Services\n\nVendor shall deliver cloud hosting with 99.9% uptime SLA.",
    ),
    DocumentPage(
        page_number=2,
        text="# 2. Payment Terms\n\nClient shall pay all undisputed invoices within 30 calendar days.",
    ),
    DocumentPage(
        page_number=3,
        text="# 3. Renewal & Termination\n\nThis agreement automatically renews for 12-month terms unless cancelled 60 days prior.",
    ),
]

EVAL_CASES: Sequence[tuple[str, int]] = [
    ("What is the uptime SLA?", 1),
    ("How many days to pay invoices?", 2),
    ("What is the cancellation notice period?", 3),
]


def _toy_embed(text: str) -> list[float]:
    lower = text.lower()
    return [
        1.0 if "uptime" in lower or "sla" in lower else 0.1,
        1.0 if "invoice" in lower or "pay" in lower else 0.1,
        1.0 if "renew" in lower or "cancel" in lower else 0.1,
    ]


async def evaluate() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        user = UserRecord(
            id="eval-user",
            email="eval@docupulse.io",
            full_name="Eval",
            hashed_password="x",
        )
        doc = DocumentRecord(
            id="eval-doc",
            owner_id="eval-user",
            filename="eval.md",
            document_type="MSA",
            page_count=3,
            char_count=200,
            chunk_count=3,
            sanitized_text="eval",
            audit_report_json="{}",
            model_used="eval",
            total_tokens=0,
        )
        session.add_all([user, doc])

        chunks = chunk_document_pages(SAMPLE_PAGES, chunk_size_chars=500, overlap_chars=50)
        repo = ChunkRepository(session)
        repo.add_all(
            [
                DocumentChunkRecord(
                    id=f"chunk-{c.chunk_index}",
                    document_id="eval-doc",
                    chunk_index=c.chunk_index,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    content=c.content,
                    token_estimate=c.token_estimate,
                    embedding=_toy_embed(c.content),
                )
                for c in chunks
            ]
        )
        await session.commit()

        hits_at_3 = 0
        mrr_total = 0.0
        for query, expected_page in EVAL_CASES:
            results = await repo.hybrid_search(
                document_id="eval-doc",
                query_text=query,
                query_embedding=_toy_embed(query),
                top_k=3,
            )
            pages = [c.page_number for c, _ in results]
            if expected_page in pages:
                hits_at_3 += 1
                mrr_total += 1.0 / (pages.index(expected_page) + 1)

        total = len(EVAL_CASES)
        print(f"RAG Eval Complete | Recall@3={hits_at_3}/{total} ({hits_at_3/total:.0%}) | MRR={mrr_total/total:.3f}")


if __name__ == "__main__":
    asyncio.run(evaluate())
