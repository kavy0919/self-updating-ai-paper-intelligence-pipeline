import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from google import genai
from google.genai import types

from src.config import GEMINI_API_KEY, GEMINI_GENERATION_MODEL
from src.db import fetch_recent_papers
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
3. Every paper you discuss MUST cite the exact paper title and arXiv URL in Markdown format: [Exact Paper Title](https://arxiv.org/abs/XXXX.XXXXX).
4. Format your response cleanly with short bullet points and bold key takeaways so it is easy to read in chat.
5. If the user's question is completely unrelated to AI, machine learning, computer science, or the provided abstracts (for example cooking, sports, weather), respond with EXACTLY:
"I cannot answer this question based on the currently indexed arXiv papers. No sufficiently relevant AI/ML papers matched your query."
"""

GENERIC_PATTERNS = [
    r"\bany\s+(\d+\s+)?papers?\b",
    r"\b(latest|newest|recent|today'?s|ingested|all)\s+(\d+\s+)?papers?\b",
    r"\bdaily\s+digest\b",
    r"\bwhat\s+papers\s+(do\s+you\s+have|are\s+indexed|were\s+ingested)\b",
    r"^(summarize|summary\s+of|list|show\s+me)\s+(the\s+)?(\d+\s+)?papers\??$",
]


def _detect_browse_intent(question: str, default_k: int) -> Tuple[bool, int]:
    q = question.strip().lower()
    num_match = re.search(r"\b([1-9]|10)\b", q)
    k = int(num_match.group(1)) if num_match else default_k

    for pat in GENERIC_PATTERNS:
        if re.search(pat, q):
            topic_tail = re.search(r"\b(about|on|for|regarding|using)\s+\w+", q)
            if not topic_tail:
                return True, k
    return False, k


def generate_grounded_digest(
    question: str,
    top_k: int = 5,
    alpha: float = 0.65,
    min_score: float = 0.25,
    category: Optional[str] = None,
    published_after: Optional[datetime] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    is_browse, requested_k = _detect_browse_intent(question, top_k)

    if is_browse:
        relevant_hits = fetch_recent_papers(
            limit=requested_k,
            category=category,
            published_after=published_after,
        )
    else:
        search_query = question
        if history and len(question.split()) <= 8:
            recent_user_msgs = [m.get("content", "") for m in history[-4:] if m.get("role") == "user"]
            if recent_user_msgs:
                search_query = f"{recent_user_msgs[-1]} {question}"

        hits = hybrid_search_papers(
            query=search_query,
            limit=requested_k,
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

    history_text = ""
    if history:
        turns = [f"{m['role'].upper()}: {m['content']}" for m in history[-4:] if m.get("content")]
        if turns:
            history_text = "Recent Conversation Context:\n" + "\n".join(turns) + "\n\n"

    prompt = (
        f"{history_text}"
        f"Current User Question: {question}\n\n"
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
        "answer": REFUSAL_MESSAGE if is_refusal else (answer_text or REFUSAL_MESSAGE),
        "grounded": not is_refusal,
        "citations": [] if is_refusal else citations,
    }
