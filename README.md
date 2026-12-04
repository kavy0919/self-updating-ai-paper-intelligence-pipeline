# Self-Updating AI Paper Intelligence Pipeline

An end-to-end, idempotent Data & AI Engineering pipeline that automatically ingests daily AI/ML research papers from the **arXiv API**, enforces schema & quality checks into **PostgreSQL**, incrementally indexes **768-d Gemini embeddings** into **Weaviate** for hybrid (BM25 + dense vector) retrieval, and serves strictly grounded RAG Q&A via **FastAPI** — orchestrated end-to-end with **Apache Airflow** and **Docker Compose**.

---

## Architecture

```mermaid
flowchart LR
    A[arXiv Atom API\ncs.AI / cs.LG / cs.CV] -->|Daily 06:00 UTC| B(Airflow DAG\nfetch_and_validate)
    B -->|Pydantic v2 Gate| C[(PostgreSQL 16\npapers_db)]
    C -->|WHERE is_embedded = FALSE| D(Airflow Task\nindex_weaviate)
    D -->|gemini-embedding-001\n768-d Matryoshka| E[(Weaviate v1.39\nHybrid BM25 + HNSW)]
    D -->|Two-Phase Commit\nis_embedded = TRUE| C
    C -->|SQL Analytical Views| F[FastAPI Service\nGET /stats]
    E -->|Hybrid Search + Citations| G[FastAPI Service\nPOST /search & /digest]

