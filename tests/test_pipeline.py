from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.main import app
from src.arxiv_client import PaperRecord, _extract_canonical_id
from src.rag import REFUSAL_MESSAGE, generate_grounded_digest

client = TestClient(app)


def test_canonical_arxiv_id_strips_versions():
    assert _extract_canonical_id("http://arxiv.org/abs/2502.12345v1") == "2502.12345"
    assert _extract_canonical_id("https://arxiv.org/abs/2411.00987v12/") == "2411.00987"


def test_paper_record_rejects_empty_title_or_short_abstract():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError):
        PaperRecord(
            arxiv_id="2501.00001",
            title="   ",
            abstract="Valid abstract that is definitely longer than thirty characters for testing.",
            authors=["Kavya Sharma"],
            primary_category="cs.AI",
            categories=["cs.AI"],
            published_date=now,
            updated_date=now,
            arxiv_url="https://arxiv.org/abs/2501.00001",
        )

    with pytest.raises(ValidationError):
        PaperRecord(
            arxiv_id="2501.00001",
            title="Valid Paper Title",
            abstract="Too short",
            authors=["Kavya Sharma"],
            primary_category="cs.AI",
            categories=["cs.AI"],
            published_date=now,
            updated_date=now,
            arxiv_url="https://arxiv.org/abs/2501.00001",
        )


@patch("src.rag.hybrid_search_papers")
def test_digest_refuses_when_no_relevant_papers(mock_search):
    mock_search.return_value = [
        {"arxiv_id": "2501.00001", "title": "Irrelevant", "score": 0.12}
    ]
    res = generate_grounded_digest("How do I bake chocolate chip cookies?", min_score=0.35)
    assert res["grounded"] is False
    assert res["citations"] == []
    assert res["answer"] == REFUSAL_MESSAGE


def test_search_validation_rejects_one_char_query():
    resp = client.post("/search", json={"query": "a"})
    assert resp.status_code == 422
