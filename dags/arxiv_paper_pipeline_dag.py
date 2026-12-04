from datetime import datetime, timedelta
from typing import Any, Dict, List

from airflow.decorators import dag, task

DEFAULT_ARGS = {
    "owner": "kavya-data-eng",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
}


@dag(
    dag_id="arxiv_paper_intelligence_pipeline",
    description="Idempotent daily arXiv AI/ML ingestion, Postgres upsert, and Weaviate vector indexing",
    schedule="0 6 * * *",  # Daily at 06:00 UTC (11:30 AM IST)
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["portfolio", "arxiv", "postgres", "weaviate", "rag"],
)
def arxiv_paper_intelligence_pipeline():

    @task(task_id="ensure_stores")
    def ensure_stores() -> str:
        """Idempotently verify PostgreSQL schema/views and Weaviate collection exist."""
        from src.db import ensure_schema
        from src.vector_store import ensure_weaviate_schema, get_weaviate_client

        ensure_schema("/opt/airflow/sql/01_schema_and_views.sql")
        with get_weaviate_client() as client:
            ensure_weaviate_schema(client)
        return "stores_ready"

    @task(task_id="fetch_and_validate")
    def fetch_and_validate(_status: str) -> List[Dict[str, Any]]:
        """Fetch newest AI/ML papers from arXiv and enforce Pydantic quality checks."""
        from src.arxiv_client import fetch_latest_papers
        from src.config import ARXIV_CATEGORIES, ARXIV_MAX_RESULTS

        papers = fetch_latest_papers(
            categories=ARXIV_CATEGORIES,
            max_results=ARXIV_MAX_RESULTS,
        )
        if not papers:
            raise ValueError("arXiv returned 0 valid papers — aborting pipeline run.")

        # Serialize datetimes cleanly to ISO strings for Airflow JSON XCom
        return [p.model_dump(mode="json") for p in papers]

    @task(task_id="upsert_postgres")
    def upsert_postgres(validated_records: List[Dict[str, Any]]) -> Dict[str, int]:
        """Idempotently upsert paper metadata into PostgreSQL."""
        from src.arxiv_client import PaperRecord
        from src.db import upsert_papers

        papers = [PaperRecord.model_validate(r) for r in validated_records]
        return upsert_papers(papers)

    @task(task_id="index_weaviate")
    def index_weaviate(upsert_stats: Dict[str, int]) -> Dict[str, Any]:
        """Embed and upsert only un-embedded PostgreSQL papers into Weaviate."""
        from src.vector_store import index_pending_papers

        vector_stats = index_pending_papers(batch_limit=100)
        return {
            "postgres_upsert": upsert_stats,
            "weaviate_index": vector_stats,
        }

    @task(task_id="verify_pipeline_quality")
    def verify_pipeline_quality(run_metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Post-load SQL data quality & vector sync audit."""
        from psycopg2.extras import RealDictCursor
        from src.db import get_connection

        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM v_pipeline_health_summary;")
            health = dict(cur.fetchone())

        if health["total_papers"] == 0:
            raise AssertionError("Data Quality Gate Failed: papers table is empty!")

        if health["pending_embedding"] > 0:
            raise AssertionError(
                f"Vector Sync Gate Failed: {health['pending_embedding']} papers still un-embedded!"
            )

        return {
            "status": "healthy",
            "total_papers": health["total_papers"],
            "embedded_papers": health["embedded_papers"],
            "pending_embedding": health["pending_embedding"],
            "run_metrics": run_metrics,
        }

    # Define explicit end-to-end DAG dependency chain
    stores = ensure_stores()
    raw_papers = fetch_and_validate(stores)
    pg_stats = upsert_postgres(raw_papers)
    vec_stats = index_weaviate(pg_stats)
    verify_pipeline_quality(vec_stats)


arxiv_paper_intelligence_pipeline()
