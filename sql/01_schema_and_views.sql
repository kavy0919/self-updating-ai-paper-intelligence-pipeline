-- 1. Core Idempotent Papers Table
CREATE TABLE IF NOT EXISTS papers (
    arxiv_id          VARCHAR(32) PRIMARY KEY,
    title             TEXT NOT NULL CHECK (char_length(btrim(title)) > 0),
    abstract          TEXT NOT NULL CHECK (char_length(btrim(abstract)) > 0),
    authors           TEXT[] NOT NULL,
    primary_category  VARCHAR(32) NOT NULL,
    categories        TEXT[] NOT NULL,
    published_date    TIMESTAMPTZ NOT NULL,
    updated_date      TIMESTAMPTZ NOT NULL,
    arxiv_url         TEXT NOT NULL,
    pdf_url           TEXT,
    is_embedded       BOOLEAN NOT NULL DEFAULT FALSE,
    embedded_at       TIMESTAMPTZ,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for fast filtering & incremental vector indexing
CREATE INDEX IF NOT EXISTS idx_papers_published_date
    ON papers (published_date DESC);

CREATE INDEX IF NOT EXISTS idx_papers_primary_category
    ON papers (primary_category);

CREATE INDEX IF NOT EXISTS idx_papers_unembedded
    ON papers (arxiv_id) WHERE is_embedded = FALSE;

-- 2. Analytical View: Daily Publication & Vector Sync Counts
CREATE OR REPLACE VIEW v_daily_ingestion_stats AS
SELECT
    DATE(published_date AT TIME ZONE 'UTC') AS published_day,
    COUNT(*)                                AS total_papers,
    COUNT(*) FILTER (WHERE is_embedded)     AS embedded_papers,
    COUNT(*) FILTER (WHERE NOT is_embedded) AS pending_embedding
FROM papers
GROUP BY DATE(published_date AT TIME ZONE 'UTC')
ORDER BY published_day DESC;

-- 3. Analytical View: Top AI/ML Categories & Topic Share
CREATE OR REPLACE VIEW v_category_trends AS
SELECT
    cat                                                    AS category,
    COUNT(*)                                               AS paper_count,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM papers), 0), 1) AS pct_of_corpus,
    MAX(published_date)                                    AS latest_paper_at
FROM papers,
LATERAL UNNEST(categories) AS cat
GROUP BY cat
ORDER BY paper_count DESC, category ASC;

-- 4. Analytical View: Live Pipeline KPI Summary (for FastAPI GET /stats)
CREATE OR REPLACE VIEW v_pipeline_health_summary AS
SELECT
    COUNT(*)                                AS total_papers,
    COUNT(*) FILTER (WHERE is_embedded)     AS embedded_papers,
    COUNT(*) FILTER (WHERE NOT is_embedded) AS pending_embedding,
    COUNT(DISTINCT primary_category)        AS distinct_primary_categories,
    MIN(published_date)                     AS earliest_published_date,
    MAX(published_date)                     AS latest_published_date,
    MAX(ingested_at)                        AS last_ingested_at
FROM papers;
