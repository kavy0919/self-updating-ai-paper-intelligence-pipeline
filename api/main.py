from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.db import get_connection
from src.rag import generate_grounded_digest
from src.vector_store import get_weaviate_client, hybrid_search_papers

app = FastAPI(
    title="Self-Updating AI Paper Intelligence API",
    description="Production hybrid BM25 + Vector Search & Grounded RAG over daily arXiv papers.",
    version="1.0.0",
)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, examples=["multimodal reasoning in vision language models"])
    limit: int = Field(default=5, ge=1, le=25)
    alpha: float = Field(default=0.65, ge=0.0, le=1.0, description="0.0 = pure BM25, 1.0 = pure vector")
    category: Optional[str] = Field(default=None, examples=["cs.AI"])
    published_after: Optional[datetime] = Field(default=None)


class DigestRequest(BaseModel):
    question: str = Field(..., min_length=5, examples=["What methods are recent papers proposing for efficient LLM reasoning?"])
    top_k: int = Field(default=5, ge=1, le=10)
    alpha: float = Field(default=0.65, ge=0.0, le=1.0)
    min_score: float = Field(default=0.35, ge=0.0, le=1.0)
    category: Optional[str] = Field(default=None)
    published_after: Optional[datetime] = Field(default=None)


@app.get("/health")
def health_check() -> Dict[str, Any]:
    pg_ok = False
    weaviate_ok = False

    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1;")
            pg_ok = cur.fetchone()[0] == 1
    except Exception:
        pg_ok = False

    try:
        with get_weaviate_client() as w_client:
            weaviate_ok = w_client.is_ready()
    except Exception:
        weaviate_ok = False

    status = "ok" if (pg_ok and weaviate_ok) else "degraded"
    return {
        "status": status,
        "services": {"postgres": pg_ok, "weaviate": weaviate_ok},
        "version": "1.0.0",
    }


@app.get("/stats")
def pipeline_stats() -> Dict[str, Any]:
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM v_pipeline_health_summary;")
            summary = dict(cur.fetchone() or {})

            cur.execute("SELECT * FROM v_category_trends LIMIT 10;")
            top_categories = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT * FROM v_daily_ingestion_stats LIMIT 7;")
            recent_days = [dict(r) for r in cur.fetchall()]

        return {
            "summary": summary,
            "top_categories": top_categories,
            "daily_ingestion": recent_days,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database stats query failed: {exc}")


@app.post("/search")
def search_papers(req: SearchRequest) -> Dict[str, Any]:
    try:
        results = hybrid_search_papers(
            query=req.query,
            limit=req.limit,
            alpha=req.alpha,
            category=req.category,
            published_after=req.published_after,
        )
        return {"query": req.query, "count": len(results), "results": results}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Hybrid search failed: {exc}")


@app.post("/digest")
def rag_digest(req: DigestRequest) -> Dict[str, Any]:
    try:
        return generate_grounded_digest(
            question=req.question,
            top_k=req.top_k,
            alpha=req.alpha,
            min_score=req.min_score,
            category=req.category,
            published_after=req.published_after,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Grounded digest generation failed: {exc}")
