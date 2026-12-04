# Self-Updating AI Paper Intelligence Pipeline

An end-to-end, idempotent **Data & AI Engineering** pipeline that automatically ingests daily AI/ML research papers from the **arXiv API**, enforces schema & quality gates into **PostgreSQL 16**, incrementally indexes **768-d Matryoshka Gemini embeddings** into **Weaviate v4** for hybrid (BM25 + dense vector) search, and serves a **Grounded Research Chat UI & REST API** via **FastAPI** — orchestrated with **Apache Airflow** and **Docker Compose**.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Write_Pipeline [Daily Automated Write Pipeline]
        A[arXiv Atom API\ncs.AI / cs.LG / cs.CV] -->|06:00 UTC| B(Airflow TaskFlow DAG\nfetch_and_validate)
        B -->|Pydantic v2 Gate| C[(PostgreSQL 16\npapers_db)]
        C -->|WHERE is_embedded = FALSE| D(Airflow Task\nindex_weaviate)
        D -->|gemini-embedding-001\n768-d Matryoshka| E[(Weaviate v1.39\nHybrid BM25 + HNSW)]
        D -->|Two-Phase Commit\nis_embedded = TRUE| C
    end

    subgraph Read_Pipeline [Real-Time Grounded Serving]
        U[Research Chat UI & API\nhttp://127.0.0.1:8000] --> R{Hybrid Intent Router}
        R -->|Browse / Latest N| C
        R -->|Topic / Paper Query| E
        C & E --> G[Pre-LLM Score Gate\n+ Gemini 3.5 Flash-Lite]
        G -->|Inline Citations or Strict Refusal| U
    end
```

---

## Key Engineering Highlights

- **End-to-End Idempotency:** Canonical arXiv ID normalization (`2612.06322v1` -> `2612.06322`), conditional PostgreSQL upserts (`ON CONFLICT ... WHERE EXCLUDED.updated_date > papers.updated_date`), and deterministic Weaviate **UUIDv5** hashes guarantee zero duplicate rows or vectors across retries.
- **Self-Healing Two-Phase Vector Sync:** PostgreSQL acts as the transactional system of record using a partial index (`WHERE is_embedded = FALSE`). Records flip to `is_embedded = TRUE` only after Weaviate confirms zero batch object failures.
- **Hybrid Search + Smart Intent Routing:** Pairs BM25 title-boosted lexical search (`title^2`) with **768-d Matryoshka dense vectors** (`alpha = 0.65`) for technical queries while routing chronological browse requests directly to PostgreSQL.
- **Hallucination-Resistant Grounded RAG:** Enforces a pre-LLM relevance gate (`min_score`) and strict Markdown citation rules (`[Paper Title](arxiv_url)`), deterministically refusing out-of-domain queries without wasting LLM tokens.
- **Resource-Conscious Local Stack:** Uses Airflow `LocalExecutor` and isolated logical databases (`airflow_db` & `papers_db`) on a single Postgres instance, cutting RAM usage by ~50% compared to Celery/Redis setups.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Orchestration** | Apache Airflow 2.9 (TaskFlow API, `LocalExecutor`) |
| **Relational Warehouse** | PostgreSQL 16 (Partial Indexes, `LATERAL UNNEST` Analytical Views) |
| **Vector Database** | Weaviate 1.39 (`weaviate-client` v4, Hybrid BM25 + HNSW, gRPC) |
| **Embeddings & LLM** | `gemini-embedding-001` (768-d) & `gemini-3.5-flash-lite` (`google-genai`) |
| **Serving & Chat UI** | FastAPI, Pydantic v2, Uvicorn, Embedded Dark-Mode Web Chat UI |
| **Testing & Infra** | Pytest, Docker & Docker Compose |

---

## Repository Structure

```text
.
├── api/
│   ├── main.py                        # FastAPI (/ Chat UI, /health, /stats, /search, /digest)
│   └── ui_html.py                     # Zero-dependency dark-mode Research Chat UI
├── dags/
│   └── arxiv_paper_pipeline_dag.py    # Scheduled 5-task Airflow TaskFlow DAG + SQL quality gate
├── sql/
│   ├── 00_init_dbs.sql                # Dual logical database bootstrap (airflow_db + papers_db)
│   └── 01_schema_and_views.sql        # Idempotent table, partial index & 3 analytical SQL views
├── src/
│   ├── config.py                      # Centralized environment configuration
│   ├── arxiv_client.py                # arXiv Atom client + Pydantic v2 data-quality validation
│   ├── db.py                          # Batch Postgres upserts, state tracking & recent-paper queries
│   ├── embeddings.py                  # Batched 768-d Gemini embeddings + exponential backoff
│   ├── vector_store.py                # Weaviate v4 collection, UUIDv5 batch & hybrid search
│   └── rag.py                         # Intent router, multi-turn query rewrite & refusal guardrails
├── tests/
│   └── test_pipeline.py               # Automated pytest suite (ID normalization, validation, refusal)
├── Dockerfile.airflow
├── Dockerfile.api
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Quickstart (Reproducible in 3 Steps)

### 1. Configure Environment
```bash
cp .env.example .env
```
Paste your free Google AI Studio key into `GEMINI_API_KEY` inside `.env`.

### 2. Start All Services
```bash
docker compose up -d --build
```
- **Grounded Research Chat UI:** `http://127.0.0.1:8000`
- **FastAPI Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`
- **Apache Airflow UI:** `http://127.0.0.1:8081` (`admin` / `admin`)

### 3. Trigger Ingestion & Run Tests
Unpause and trigger `arxiv_paper_intelligence_pipeline` in the Airflow UI (`:8081`), then run the test suite:
```bash
docker exec -it paper_fastapi pytest -v
```

---

## API Endpoints

| Method & Path | Description |
|---|---|
| `GET /` | Interactive Grounded Research Chat UI with category filters & source cards |
| `GET /health` | Live readiness check across PostgreSQL and Weaviate |
| `GET /stats` | Real-time ingestion counts, sync status & category share from SQL views |
| `POST /search` | Hybrid BM25 + 768-d vector retrieval with category & date filters |
| `POST /digest` | Multi-turn grounded RAG synthesis with inline arXiv links & refusal gate |
