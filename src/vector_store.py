import argparse
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import weaviate
from weaviate.classes.config import Configure, DataType, Property, Tokenization
from weaviate.classes.query import Filter, MetadataQuery
from weaviate.util import generate_uuid5

from src.config import (
    WEAVIATE_COLLECTION,
    WEAVIATE_GRPC_PORT,
    WEAVIATE_HOST,
    WEAVIATE_HTTP_PORT,
)
from src.db import fetch_unembedded_papers, mark_papers_embedded
from src.embeddings import embed_documents, embed_query, format_paper_for_embedding

logger = logging.getLogger(__name__)


def get_weaviate_client() -> weaviate.WeaviateClient:
    return weaviate.connect_to_custom(
        http_host=WEAVIATE_HOST,
        http_port=WEAVIATE_HTTP_PORT,
        http_secure=False,
        grpc_host=WEAVIATE_HOST,
        grpc_port=WEAVIATE_GRPC_PORT,
        grpc_secure=False,
    )


def ensure_weaviate_schema(client: weaviate.WeaviateClient) -> None:
    if client.collections.exists(WEAVIATE_COLLECTION):
        return

    logger.info("Creating Weaviate collection '%s'...", WEAVIATE_COLLECTION)
    client.collections.create(
        name=WEAVIATE_COLLECTION,
        vector_config=Configure.Vectors.self_provided(),
        properties=[
            Property(name="arxiv_id", data_type=DataType.TEXT, tokenization=Tokenization.FIELD),
            Property(name="title", data_type=DataType.TEXT),
            Property(name="abstract", data_type=DataType.TEXT),
            Property(name="authors", data_type=DataType.TEXT_ARRAY),
            Property(name="primary_category", data_type=DataType.TEXT, tokenization=Tokenization.FIELD),
            Property(name="categories", data_type=DataType.TEXT_ARRAY, tokenization=Tokenization.FIELD),
            Property(name="published_date", data_type=DataType.DATE),
            Property(name="arxiv_url", data_type=DataType.TEXT, tokenization=Tokenization.FIELD),
        ],
    )


def index_pending_papers(batch_limit: int = 100) -> Dict[str, int]:
    pending = fetch_unembedded_papers(limit=batch_limit)
    if not pending:
        logger.info("No un-embedded papers found in PostgreSQL. Skipping vector indexing.")
        return {"pending": 0, "indexed": 0, "failed": 0}

    texts = [format_paper_for_embedding(p) for p in pending]
    vectors = embed_documents(texts)

    with get_weaviate_client() as client:
        ensure_weaviate_schema(client)
        collection = client.collections.use(WEAVIATE_COLLECTION)

        with collection.batch.dynamic() as batch:
            for paper, vector in zip(pending, vectors):
                pub_dt = paper["published_date"]
                if isinstance(pub_dt, datetime) and pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)

                batch.add_object(
                    uuid=generate_uuid5(paper["arxiv_id"]),
                    vector=vector,
                    properties={
                        "arxiv_id": paper["arxiv_id"],
                        "title": paper["title"],
                        "abstract": paper["abstract"],
                        "authors": paper["authors"],
                        "primary_category": paper["primary_category"],
                        "categories": paper["categories"],
                        "published_date": pub_dt.isoformat() if isinstance(pub_dt, datetime) else pub_dt,
                        "arxiv_url": paper["arxiv_url"],
                    },
                )

        failed_objs = collection.batch.failed_objects or []
        failed_uuids = {str(f.original_uuid) for f in failed_objs if f.original_uuid}

    succeeded_ids = [
        p["arxiv_id"]
        for p in pending
        if str(generate_uuid5(p["arxiv_id"])) not in failed_uuids
    ]
    mark_papers_embedded(succeeded_ids)

    summary = {
        "pending": len(pending),
        "indexed": len(succeeded_ids),
        "failed": len(pending) - len(succeeded_ids),
    }
    logger.info("Weaviate indexing complete: %s", summary)
    return summary


def hybrid_search_papers(
    query: str,
    limit: int = 5,
    alpha: float = 0.65,
    category: Optional[str] = None,
    published_after: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    query_vec = embed_query(query)

    filters_list = []
    if category:
        filters_list.append(Filter.by_property("categories").contains_any([category]))
    if published_after:
        dt = published_after if published_after.tzinfo else published_after.replace(tzinfo=timezone.utc)
        filters_list.append(Filter.by_property("published_date").greater_or_equal(dt))

    combined_filter = Filter.all_of(filters_list) if filters_list else None

    with get_weaviate_client() as client:
        if not client.collections.exists(WEAVIATE_COLLECTION):
            return []
        collection = client.collections.use(WEAVIATE_COLLECTION)
        response = collection.query.hybrid(
            query=query,
            vector=query_vec,
            query_properties=["title^2", "abstract"],
            alpha=alpha,
            limit=limit,
            filters=combined_filter,
            return_metadata=MetadataQuery(score=True),
        )

        results = []
        for obj in response.objects:
            props = dict(obj.properties)
            if isinstance(props.get("published_date"), datetime):
                props["published_date"] = props["published_date"].isoformat()
            props["score"] = round(float(obj.metadata.score or 0.0), 4)
            results.append(props)
        return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", type=str, default=None, help="Run a test hybrid search query")
    parser.add_argument("--category", type=str, default=None, help="Optional arXiv category filter")
    args = parser.parse_args()

    stats = index_pending_papers()
    print("\n✅ Vector Indexing Summary:", stats)

    if args.query:
        hits = hybrid_search_papers(query=args.query, limit=3, category=args.category)
        print(f"\n🔍 Top {len(hits)} Hybrid Search Results for '{args.query}':")
        for idx, h in enumerate(hits, 1):
            print(f"  {idx}. [{h['arxiv_id']}] {h['title']} (score={h['score']}, cat={h['primary_category']})")
            print(f"     🔗 {h['arxiv_url']}")
