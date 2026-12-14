"""RAG package: Chroma vector store + grounded Ollama answers."""

from .service import answer_with_rag, ingest_all, rag_status, retrieve

__all__ = ["answer_with_rag", "ingest_all", "rag_status", "retrieve"]
