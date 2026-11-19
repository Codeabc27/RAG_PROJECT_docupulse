import math
import re
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.chunk import DocumentChunkRecord

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(query_tokens: list[str], content: str, doc_freq: Counter[str], total_docs: int) -> float:
    """Compute BM25-inspired keyword relevance score."""
    if not query_tokens or not content:
        return 0.0
    content_tokens = _TOKEN_RE.findall(content.lower())
    if not content_tokens:
        return 0.0
    tf = Counter(content_tokens)
    score = 0.0
    k1 = 1.5
    for term in query_tokens:
        freq = tf.get(term, 0)
        if freq == 0:
            continue
        df = doc_freq.get(term, 1)
        idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))
        score += idf * ((freq * (k1 + 1.0)) / (freq + k1))
    return score


class ChunkRepository:
    """Data access and hybrid retrieval for indexed document chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add_all(self, chunks: list[DocumentChunkRecord]) -> None:
        self._session.add_all(chunks)

    async def get_by_document(self, document_id: str) -> list[DocumentChunkRecord]:
        stmt = (
            select(DocumentChunkRecord)
            .where(DocumentChunkRecord.document_id == document_id)
            .order_by(DocumentChunkRecord.chunk_index)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def hybrid_search(
        self,
        document_id: str,
        query_text: str,
        query_embedding: list[float],
        top_k: int = 5,
        rrf_k: int = 60,
    ) -> list[tuple[DocumentChunkRecord, float]]:
        """Rank document chunks using dense vector + sparse keyword Reciprocal Rank Fusion."""
        chunks = await self.get_by_document(document_id)
        if not chunks:
            return []

        # 1. Dense vector ranking
        vector_scored = sorted(
            chunks,
            key=lambda c: _cosine_similarity(query_embedding, c.embedding),
            reverse=True,
        )
        vector_ranks = {c.id: rank for rank, c in enumerate(vector_scored, start=1)}

        # 2. Sparse BM25-style keyword ranking
        query_tokens = list(dict.fromkeys(_TOKEN_RE.findall(query_text.lower())))
        doc_freq: Counter[str] = Counter()
        for chunk in chunks:
            unique_terms = set(_TOKEN_RE.findall(chunk.content.lower()))
            for term in query_tokens:
                if term in unique_terms:
                    doc_freq[term] += 1

        keyword_scored = sorted(
            chunks,
            key=lambda c: _keyword_score(query_tokens, c.content, doc_freq, len(chunks)),
            reverse=True,
        )
        keyword_ranks = {c.id: rank for rank, c in enumerate(keyword_scored, start=1)}

        # 3. Reciprocal Rank Fusion (RRF)
        fused: list[tuple[DocumentChunkRecord, float]] = []
        for chunk in chunks:
            v_rank = vector_ranks[chunk.id]
            k_rank = keyword_ranks[chunk.id]
            rrf_score = (1.0 / (rrf_k + v_rank)) + (1.0 / (rrf_k + k_rank))
            fused.append((chunk, round(rrf_score, 6)))

        fused.sort(key=lambda item: item[1], reverse=True)
        return fused[:top_k]

    async def get_neighbor_chunks(
        self, document_id: str, chunk_indices: set[int]
    ) -> list[DocumentChunkRecord]:
        """Fetch chunks matching the given indices for context-window expansion."""
        if not chunk_indices:
            return []
        stmt = (
            select(DocumentChunkRecord)
            .where(
                DocumentChunkRecord.document_id == document_id,
                DocumentChunkRecord.chunk_index.in_(sorted(chunk_indices)),
            )
            .order_by(DocumentChunkRecord.chunk_index)
        )
        return list((await self._session.execute(stmt)).scalars().all())
