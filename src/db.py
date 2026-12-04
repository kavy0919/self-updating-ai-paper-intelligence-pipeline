import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from src.arxiv_client import PaperRecord
from src.config import (
    ARXIV_CATEGORIES,
    ARXIV_MAX_RESULTS,
    PAPERS_DB,
    POSTGRES_HOST,
    POSTGRES_PASSWORD,
    POSTGRES_PORT,
    POSTGRES_USER,
)

logger = logging.getLogger(__name__)


def get_connection():
    return psycopg2.connect(
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
        dbname=PAPERS_DB,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
    )


def ensure_schema(sql_file: str = "sql/01_schema_and_views.sql") -> None:
    path = Path(sql_file)
    if not path.exists():
        return
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(path.read_text(encoding="utf-8"))
        conn.commit()


def upsert_papers(papers: List[PaperRecord]) -> Dict[str, int]:
    if not papers:
        return {"fetched": 0, "inserted": 0, "updated": 0, "skipped_duplicates": 0}

    rows = [
        (
            p.arxiv_id,
            p.title,
            p.abstract,
            p.authors,
            p.primary_category,
            p.categories,
            p.published_date,
            p.updated_date,
            p.arxiv_url,
            p.pdf_url,
        )
        for p in papers
    ]

    upsert_sql = """
        INSERT INTO papers (
            arxiv_id, title, abstract, authors, primary_category, categories,
            published_date, updated_date, arxiv_url, pdf_url
        )
        VALUES %s
        ON CONFLICT (arxiv_id) DO UPDATE SET
            title            = EXCLUDED.title,
            abstract         = EXCLUDED.abstract,
            authors          = EXCLUDED.authors,
            primary_category = EXCLUDED.primary_category,
            categories       = EXCLUDED.categories,
            updated_date     = EXCLUDED.updated_date,
            arxiv_url        = EXCLUDED.arxiv_url,
            pdf_url          = EXCLUDED.pdf_url,
            is_embedded      = FALSE,
            ingested_at      = NOW()
        WHERE EXCLUDED.updated_date > papers.updated_date
        RETURNING arxiv_id, (xmax = 0) AS is_insert;
    """

    with get_connection() as conn, conn.cursor() as cur:
        returned = execute_values(cur, upsert_sql, rows, fetch=True)
        conn.commit()

    inserted = sum(1 for _, is_ins in returned if is_ins)
    updated = sum(1 for _, is_ins in returned if not is_ins)
    skipped = len(papers) - inserted - updated

    return {
        "fetched": len(papers),
        "inserted": inserted,
        "updated": updated,
        "skipped_duplicates": skipped,
    }


def fetch_unembedded_papers(limit: int = 100) -> List[Dict]:
    query = """
        SELECT arxiv_id, title, abstract, authors, primary_category,
               categories, published_date, arxiv_url
        FROM papers
        WHERE is_embedded = FALSE
        ORDER BY published_date DESC
        LIMIT %s;
    """
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(query, (limit,))
        return [dict(r) for r in cur.fetchall()]


def fetch_recent_papers(
    limit: int = 5,
    category: Optional[str] = None,
    published_after: Optional[datetime] = None,
) -> List[Dict]:
    clauses = ["1=1"]
    params: List = []
    if category:
        clauses.append("%s = ANY(categories)")
        params.append(category)
    if published_after:
        clauses.append("published_date >= %s")
        params.append(published_after)

    params.append(limit)
    query = f"""
        SELECT arxiv_id, title, abstract, authors, primary_category,
               categories, published_date, arxiv_url
        FROM papers
        WHERE {' AND '.join(clauses)}
        ORDER BY published_date DESC
        LIMIT %s;
    """
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(query, tuple(params))
        rows = []
        for r in cur.fetchall():
            item = dict(r)
            if isinstance(item.get("published_date"), datetime):
                item["published_date"] = item["published_date"].isoformat()
            item["score"] = 1.0
            rows.append(item)
        return rows


def mark_papers_embedded(arxiv_ids: List[str]) -> int:
    if not arxiv_ids:
        return 0
    query = """
        UPDATE papers
        SET is_embedded = TRUE,
            embedded_at = NOW()
        WHERE arxiv_id = ANY(%s);
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(query, (arxiv_ids,))
        updated = cur.rowcount
        conn.commit()
        return updated
