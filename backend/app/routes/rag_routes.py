"""RAG ingest / query / grounded answer API."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..database import get_session
from ..rag import service as rag

router = APIRouter(prefix="/api/rag", tags=["rag"])


class RagQuery(BaseModel):
    query: str = Field(min_length=1)
    collections: list[str] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class RagAnswer(BaseModel):
    question: str = Field(min_length=1)


@router.get("/status")
def status():
    return rag.rag_status()


@router.post("/ingest")
def ingest(session: Session = Depends(get_session)):
    return rag.ingest_all(session)


@router.post("/query")
def query(body: RagQuery):
    hits = rag.retrieve(body.query, collections=body.collections, top_k=body.top_k)
    return {"ok": True, "hits": hits, "count": len(hits)}


@router.post("/answer")
def answer(body: RagAnswer, session: Session = Depends(get_session)):
    return rag.answer_with_rag(body.question, session=session)
