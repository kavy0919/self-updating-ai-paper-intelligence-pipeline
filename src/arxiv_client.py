import logging
import re
from datetime import datetime
from typing import List, Optional

import feedparser
import httpx
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)

ARXIV_API_URL = "https://export.arxiv.org/api/query"


class PaperRecord(BaseModel):
    arxiv_id: str
    title: str
    abstract: str
    authors: List[str] = Field(min_length=1)
    primary_category: str
    categories: List[str] = Field(min_length=1)
    published_date: datetime
    updated_date: datetime
    arxiv_url: str
    pdf_url: Optional[str] = None

    @field_validator("title")
    @classmethod
    def clean_and_validate_title(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Paper title cannot be empty.")
        return cleaned

    @field_validator("abstract")
    @classmethod
    def clean_and_validate_abstract(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if len(cleaned) < 30:
            raise ValueError("Paper abstract is empty or suspiciously short.")
        return cleaned


def _extract_canonical_id(entry_id: str) -> str:
    raw_id = entry_id.rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"v\d+$", "", raw_id)


def fetch_latest_papers(categories: List[str], max_results: int = 50) -> List[PaperRecord]:
    query_str = " OR ".join(f"cat:{cat}" for cat in categories)
    params = {
        "search_query": query_str,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "start": 0,
        "max_results": max_results,
    }
    headers = {
        "User-Agent": "AIPaperIntelligencePipeline/1.0 (Portfolio Project; mailto:admin@example.com)"
    }

    logger.info("Fetching up to %d papers for categories: %s", max_results, categories)
    with httpx.Client(timeout=30.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(ARXIV_API_URL, params=params)
        resp.raise_for_status()

    feed = feedparser.parse(resp.text)
    seen_ids = set()
    valid_papers: List[PaperRecord] = []
    rejected_count = 0

    for entry in feed.entries:
        try:
            arxiv_id = _extract_canonical_id(entry.id)
            if arxiv_id in seen_ids:
                continue

            authors = [a.get("name", "").strip() for a in entry.get("authors", []) if a.get("name")]
            tags = [t.get("term", "").strip() for t in entry.get("tags", []) if t.get("term")]
            primary_cat = entry.get("arxiv_primary_category", {}).get("term") or (
                tags[0] if tags else "unknown"
            )

            pdf_url = next(
                (lnk.get("href") for lnk in entry.get("links", []) if lnk.get("type") == "application/pdf"),
                f"https://arxiv.org/pdf/{arxiv_id}.pdf",
            )

            paper = PaperRecord(
                arxiv_id=arxiv_id,
                title=entry.title,
                abstract=entry.summary,
                authors=authors,
                primary_category=primary_cat,
                categories=tags or [primary_cat],
                published_date=datetime.fromisoformat(entry.published.replace("Z", "+00:00")),
                updated_date=datetime.fromisoformat(entry.updated.replace("Z", "+00:00")),
                arxiv_url=f"https://arxiv.org/abs/{arxiv_id}",
                pdf_url=pdf_url,
            )
            seen_ids.add(arxiv_id)
            valid_papers.append(paper)
        except Exception as exc:
            rejected_count += 1
            logger.warning("Skipping malformed arXiv entry: %s", exc)

    logger.info("Validated %d papers (%d rejected by quality checks).", len(valid_papers), rejected_count)
    return valid_papers
