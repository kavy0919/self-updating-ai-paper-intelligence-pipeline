import logging
import time
from typing import Dict, List

from google import genai
from google.genai import types

from src.config import EMBEDDING_DIM, GEMINI_API_KEY, GEMINI_EMBEDDING_MODEL

logger = logging.getLogger(__name__)


def _get_genai_client() -> genai.Client:
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is missing or still set to placeholder in .env!"
        )
    return genai.Client(api_key=GEMINI_API_KEY)


def format_paper_for_embedding(paper: Dict) -> str:
    categories = ", ".join(paper.get("categories") or [paper.get("primary_category", "")])
    return (
        f"Title: {paper['title']}\n"
        f"Categories: {categories}\n"
        f"Abstract: {paper['abstract']}"
    )


def embed_documents(texts: List[str], batch_size: int = 20) -> List[List[float]]:
    if not texts:
        return []

    client = _get_genai_client()
    all_vectors: List[List[float]] = []

    for start in range(0, len(texts), batch_size):
        chunk = texts[start : start + batch_size]
        for attempt in range(1, 4):
            try:
                res = client.models.embed_content(
                    model=GEMINI_EMBEDDING_MODEL,
                    contents=chunk,
                    config=types.EmbedContentConfig(
                        task_type="RETRIEVAL_DOCUMENT",
                        output_dimensionality=EMBEDDING_DIM,
                    ),
                )
                all_vectors.extend([emb.values for emb in res.embeddings])
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                wait_s = 5 * attempt
                logger.warning("Embedding batch retry %d/3 after error (%s). Waiting %ds...", attempt, exc, wait_s)
                time.sleep(wait_s)

        if start + batch_size < len(texts):
            time.sleep(1.0)

    return all_vectors


def embed_query(query: str) -> List[float]:
    client = _get_genai_client()
    res = client.models.embed_content(
        model=GEMINI_EMBEDDING_MODEL,
        contents=query,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBEDDING_DIM,
        ),
    )
    return res.embeddings[0].values
