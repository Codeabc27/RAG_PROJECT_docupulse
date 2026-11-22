import math
import re
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docupulse.models.chunk import DocumentChunkRecord

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length embedding vectors.

    HOW: Measures the cosine of the angle between vectors `a` and `b`
    (`dot(a, b) / (||a|| * ||b||)`), returning a value in `[-1.0, 1.0]` where
    higher means semantically closer. Returns `0.0` on empty/mismatched vectors.
    """
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(
    query_tokens: list[str],
    content: str,
    doc_freq: Counter[str],
    total_docs: int,
) -> float:
    """Compute a BM25-inspired keyword relevance score for a single chunk.

    WHY: Semantic embeddings can miss exact numbers, dates, or legal clauses.
    Keyword scoring boosts chunks containing rare query terms (via IDF) while
    diminishing repeated occurrences of the same word (via `k1 = 1.5`).
    """
    if not query_tokens or not content:
        return 0.0
    content_tokens = _TOKEN_RE.findall(content.lower())
    if not content_tokens:
        return 0.0

    term_counts = Counter(content_tokens)
    score = 0.0
    k1 = 1.5
    for term in query_tokens:
        freq = term_counts.get(term, 0)
        if freq == 0:
            continue
        df = doc_freq.get(term, 1)
        idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))
        score += idf * ((freq * (k1 + 1.0)) / (freq + k1))
    return score


def _rank_by_vector(
    chunks: list[DocumentChunkRecord], query_embedding: list[float]
) -> dict[str, int]:
    """Return `{chunk_id: 1_based_rank}` sorted by cosine similarity descending."""
    ordered = sorted(
        chunks,
        key=lambda chunk: _cosine_similarity(query_embedding, chunk.embedding),
        reverse=True,
    )
    return {chunk.id: rank for rank, chunk in enumerate(ordered, start=1)}


def _rank_by_keyword(
    chunks: list[DocumentChunkRecord], query_text: str
) -> dict[str, int]:
    """Return `{chunk_id: 1_based_rank}` sorted by BM25 keyword relevance descending."""
    # Deduplicate query tokens while preserving order.
    query_tokens = list(dict.fromkeys(_TOKEN_RE.findall(query_text.lower())))

    # Count how many chunks contain each query term (document frequency).
    doc_freq: Counter[str] = Counter()
    for chunk in chunks:
        unique_terms = set(_TOKEN_RE.findall(chunk.content.lower()))
        for term in query_tokens:
            if term in unique_terms:
                doc_freq[term] += 1

    ordered = sorted(
        chunks,
        key=lambda chunk: _keyword_score(
            query_tokens, chunk.content, doc_freq, len(chunks)
        ),
        reverse=True,
    )
    return {chunk.id: rank for rank, chunk in enumerate(ordered, start=1)}


class ChunkRepository:
    """Data access and hybrid (vector + keyword) retrieval for document chunks.

    WHAT: Stores chunk embeddings and runs Reciprocal Rank Fusion (RRF) search
    plus neighbor-chunk lookups for context expansion.
    CONNECTION: Called by `DocumentService` during indexing and by
    `HybridRetrievalService` (`services/retrieval.py`) during RAG Q&A.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add_all(self, chunks: list[DocumentChunkRecord]) -> None:
        """Stage a list of `DocumentChunkRecord` rows in the current session."""
        self._session.add_all(chunks)

    async def get_by_document(self, document_id: str) -> list[DocumentChunkRecord]:
        """Fetch all chunks for a document ordered by `chunk_index`."""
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
        """Rank document chunks using dense vector + sparse keyword Reciprocal Rank Fusion.

        HOW:
        1. Rank all chunks by vector cosine similarity (semantic meaning).
        2. Rank all chunks by BM25 keyword score (exact terms/numbers).
        3. Combine both ranks with RRF: `score = 1/(rrf_k + v_rank) + 1/(rrf_k + k_rank)`.
        WHY: RRF merges two incompatible score scales using only rank positions;
        `rrf_k=60` is the standard smoothing constant that prevents top-1 spikes
        from dominating over chunks that rank well in both lists.
        """
        chunks = await self.get_by_document(document_id)
        if not chunks:
            return []

        vector_ranks = _rank_by_vector(chunks, query_embedding)
        keyword_ranks = _rank_by_keyword(chunks, query_text)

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
        """Fetch chunks matching `chunk_indices` to expand surrounding context."""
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
