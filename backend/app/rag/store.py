"""Chroma persistent vector store (lazy singleton)."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import chromadb
from chromadb.utils import embedding_functions

from ..config import CHROMA_PATH, EMBEDDING_MODEL, OLLAMA_HOST, RAG_TOP_K

COLLECTIONS = ("profile", "answers", "policies", "applications")


class OllamaEmbeddingFunction(embedding_functions.EmbeddingFunction):
    """Optional Ollama embeddings; falls back if the model is missing."""

    def __init__(self, model: str, host: str):
        self.model = model
        self.host = host.rstrip("/")
        self._ok: bool | None = None

    def _available(self) -> bool:
        if self._ok is not None:
            return self._ok
        try:
            import httpx

            with httpx.Client(timeout=3.0) as client:
                r = client.post(
                    f"{self.host}/api/embeddings",
                    json={"model": self.model, "prompt": "ping"},
                )
                self._ok = r.status_code == 200 and bool(r.json().get("embedding"))
        except Exception:  # noqa: BLE001
            self._ok = False
        return self._ok

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A003 — chroma API
        if not self._available():
            raise RuntimeError("ollama embeddings unavailable")
        import httpx

        out: list[list[float]] = []
        with httpx.Client(timeout=60.0) as client:
            for text in input:
                r = client.post(
                    f"{self.host}/api/embeddings",
                    json={"model": self.model, "prompt": text},
                )
                r.raise_for_status()
                out.append(r.json()["embedding"])
        return out


@lru_cache(maxsize=1)
def get_client() -> chromadb.PersistentClient:
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_PATH))


@lru_cache(maxsize=1)
def get_embedding_fn():
    ollama_fn = OllamaEmbeddingFunction(EMBEDDING_MODEL, OLLAMA_HOST)
    try:
        if ollama_fn._available():  # noqa: SLF001 — probe once
            return ollama_fn, f"ollama:{EMBEDDING_MODEL}"
    except Exception:  # noqa: BLE001
        pass
    # Local default MiniLM via Chroma — no extra Ollama model required
    return embedding_functions.DefaultEmbeddingFunction(), "chroma-default"


def get_collection(name: str):
    if name not in COLLECTIONS:
        raise ValueError(f"Unknown collection: {name}")
    client = get_client()
    emb, _ = get_embedding_fn()
    return client.get_or_create_collection(
        name=f"jam_{name}",
        embedding_function=emb,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_docs(
    collection: str,
    ids: list[str],
    documents: list[str],
    metadatas: list[dict[str, Any]] | None = None,
) -> int:
    if not ids:
        return 0
    col = get_collection(collection)
    col.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas or [{"source": collection} for _ in ids],
    )
    return len(ids)


def query_collection(
    collection: str,
    query: str,
    n_results: int | None = None,
) -> list[dict[str, Any]]:
    col = get_collection(collection)
    k = n_results or RAG_TOP_K
    if col.count() == 0:
        return []
    k = min(k, col.count())
    res = col.query(query_texts=[query], n_results=k)
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    ids = res.get("ids", [[]])[0]
    dists = res.get("distances", [[]])[0]
    out = []
    for i, doc in enumerate(docs):
        out.append(
            {
                "id": ids[i] if i < len(ids) else "",
                "document": doc,
                "metadata": metas[i] if i < len(metas) else {},
                "distance": dists[i] if i < len(dists) else None,
                "collection": collection,
            }
        )
    return out


def collection_counts() -> dict[str, int]:
    counts = {}
    for name in COLLECTIONS:
        try:
            counts[name] = get_collection(name).count()
        except Exception:  # noqa: BLE001
            counts[name] = 0
    return counts
