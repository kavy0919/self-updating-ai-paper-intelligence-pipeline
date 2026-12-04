import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from src.config import GEMINI_API_KEY, GEMINI_GENERATION_MODEL
from src.vector_store import hybrid_search_papers

logger = logging.getLogger(__name__)

REFUSAL_MESSAGE = (
    "I cannot answer this question based on the currently indexed arXiv papers. "
    "No sufficiently relevant AI/ML papers matched your query."
)

SYSTEM_INSTRUCTION = """You are an AI Research Intelligence Assistant.
Rules you MUST follow strictly:
1. Answer ONLY using facts explicitly stated in the provided arXiv paper abstracts.
2. NEVER use outside knowledge or guess beyond the abstracts.
3. Every claim MUST cite the exact paper title and arXiv URL in Markdown format: [Exact Paper Title](https://arxiv.org/abs/XXXX.XXXXX).
4. If the provided abstracts do not directly answer the user's question, respond with EXACTLY:
"I cannot answer this question based on the currently indexed arXiv papers. No sufficiently relevant AI/ML papers matched your query."
"""


def generate_grounded_digest(
    question: str,
    top_k: int = 5,
    alpha: float = 0.65,
    min_score: float = 0.35,
    category: Optional[str] = None,
    published_after: Optional[datetime] = None,
) -> Dict[str, Any]:
    hits = hybrid_search_papers(
        query=question,
        limit=top_k,
        alpha=alpha,
        category=category,
        published_after=published_after,
    )

    relevant_hits = [h for h in hits if h.get("score", 0.0) >= min_score]
    if not relevant_hits:
        return {
            "question": question,
            "answer": REFUSAL_MESSAGE,
            "grounded": False,
            "citations": [],
        }

    context_blocks: List[str] = []
    citations: List[Dict[str, Any]] = []

    for idx, p in enumerate(relevant_hits, 1):
        context_blocks.append(
            f"[{idx}] Title: {p['title']}\n"
            f"arXiv ID: {p['arxiv_id']}\n"
            f"URL: {p['arxiv_url']}\n"
            f"Published: {p['published_date']}\n"
            f"Categories: {', '.join(p.get('categories') or [])}\n"
            f"Abstract: {p['abstract']}"
        )
        citations.append(
            {
                "arxiv_id": p["arxiv_id"],
                "title": p["title"],
                "arxiv_url": p["arxiv_url"],
                "primary_category": p["primary_category"],
                "published_date": p["published_date"],
                "score": p["score"],
            }
        )

    prompt = (
        f"User Question: {question}\n\n"
        f"Retrieved arXiv Papers:\n\n" + "\n\n---\n\n".join(context_blocks)
    )

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_GENERATION_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.1,
        ),
    )

    answer_text = (response.text or "").strip()
    is_refusal = REFUSAL_MESSAGE.lower() in answer_text.lower()

    return {
        "question": question,
        "answer": answer_text or REFUSAL_MESSAGE,
        "grounded": not is_refusal,
        "citations": [] if is_refusal else citations,
    }
