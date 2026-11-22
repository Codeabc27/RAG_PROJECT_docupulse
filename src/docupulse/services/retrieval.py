from dataclasses import dataclass

from docupulse.models.chunk import DocumentChunkRecord
from docupulse.repositories.chunk_repo import ChunkRepository
from docupulse.schemas.audit import RetrievedChunkSummary
from docupulse.services.embeddings import EmbeddingProvider


@dataclass
class RetrievedContext:
    """Structured retrieval output passed to the grounded Q&A generator."""

    primary_chunks: list[tuple[DocumentChunkRecord, float]]
    expanded_chunks: list[DocumentChunkRecord]
    summaries: list[RetrievedChunkSummary]
    prompt_context: str


class HybridRetrievalService:
    """Executes hybrid (vector + keyword RRF) retrieval with neighbor expansion.

    WHAT: Turns a user question into an XML `<retrieved_context>` block
    containing the most relevant document chunks and their immediate neighbors.
    HOW:
    1. Embeds the question into a vector.
    2. Runs `ChunkRepository.hybrid_search()` (semantic + BM25 RRF).
    3. Expands the top 3 hits by fetching `chunk_index - 1` and `chunk_index + 1`
       so answers aren't lost across chunk boundaries.
    CONNECTION: Called by `DocumentService.ask_rag_question()`, and its output
    is passed to `GeminiAuditService.answer_rag_question()`.
    """

    def __init__(
        self,
        chunk_repo: ChunkRepository,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._chunk_repo = chunk_repo
        self._embeddings = embedding_provider

    async def retrieve(
        self,
        document_id: str,
        question: str,
        top_k: int = 5,
        expand_neighbors: bool = True,
    ) -> RetrievedContext:
        """Retrieve top-K ranked chunks and optionally expand surrounding neighbors."""
        query_embedding = await self._embeddings.embed_query(question)
        ranked = await self._chunk_repo.hybrid_search(
            document_id=document_id,
            query_text=question,
            query_embedding=query_embedding,
            top_k=top_k,
        )

        if not ranked:
            return RetrievedContext(
                primary_chunks=[],
                expanded_chunks=[],
                summaries=[],
                prompt_context="",
            )

        if expand_neighbors:
            # Expand the top 3 hits with +/- 1 neighbor chunks so split clauses
            # or multi-sentence answers stay intact in the LLM context.
            needed_indices: set[int] = set()
            for chunk, _ in ranked[:3]:
                needed_indices.update(
                    {max(0, chunk.chunk_index - 1), chunk.chunk_index, chunk.chunk_index + 1}
                )
            for chunk, _ in ranked[3:]:
                needed_indices.add(chunk.chunk_index)
            expanded = await self._chunk_repo.get_neighbor_chunks(
                document_id, needed_indices
            )
        else:
            expanded = [chunk for chunk, _ in ranked]

        summaries = [
            RetrievedChunkSummary(
                chunk_id=chunk.id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                score=score,
                preview=chunk.content[:180].replace("\n", " ").strip(),
            )
            for chunk, score in ranked
        ]

        blocks: list[str] = []
        for chunk in expanded:
            section_attr = (
                f' section="{chunk.section_title}"' if chunk.section_title else ""
            )
            blocks.append(
                f'<chunk id="{chunk.id}" page="{chunk.page_number}"{section_attr}>\n'
                f"{chunk.content}\n"
                f"</chunk>"
            )

        prompt_context = (
            "<retrieved_context>\n" + "\n\n".join(blocks) + "\n</retrieved_context>"
        )

        return RetrievedContext(
            primary_chunks=ranked,
            expanded_chunks=expanded,
            summaries=summaries,
            prompt_context=prompt_context,
        )
