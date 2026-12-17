-- STI-204: Iceberg Gold Taxonomy, Trend Entities & Aliases (Trino + Iceberg REST Catalog)
-- Retention policy (Demo): 60 days for trend_evidence.

CREATE SCHEMA IF NOT EXISTS iceberg.sti_gold;

-- 1. trend_entities (Canonical Trend)
CREATE TABLE IF NOT EXISTS iceberg.sti_gold.trend_entities (
    trend_id VARCHAR NOT NULL,
    canonical_name VARCHAR NOT NULL,
    canonical_key VARCHAR NOT NULL,
    primary_category VARCHAR,
    secondary_tags ARRAY(VARCHAR),
    language VARCHAR,
    taxonomy_version VARCHAR NOT NULL,
    created_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['taxonomy_version']
);

-- 2. trend_aliases (Hashtag / Keyword / Slang mapping, preserves raw_alias)
CREATE TABLE IF NOT EXISTS iceberg.sti_gold.trend_aliases (
    alias_id VARCHAR NOT NULL,
    trend_id VARCHAR NOT NULL,
    platform VARCHAR NOT NULL,
    alias_type VARCHAR NOT NULL,
    raw_alias VARCHAR NOT NULL,
    normalized_alias VARCHAR NOT NULL,
    ascii_folded_alias VARCHAR,
    language VARCHAR,
    match_method VARCHAR NOT NULL,
    confidence DECIMAL(5, 4) NOT NULL,
    evidence_observation_id VARCHAR,
    algorithm_version VARCHAR NOT NULL,
    created_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET'
);

-- 3. trend_evidence (Bridge between trend_id and Silver/Gold evidence)
-- Grain: (trend_id, evidence_type, evidence_id, algorithm_version)
CREATE TABLE IF NOT EXISTS iceberg.sti_gold.trend_evidence (
    trend_id VARCHAR NOT NULL,
    evidence_type VARCHAR NOT NULL,
    evidence_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    membership_confidence DECIMAL(5, 4),
    match_method VARCHAR NOT NULL,
    algorithm_version VARCHAR NOT NULL,
    observed_at TIMESTAMP(6) WITH TIME ZONE,
    collected_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['market_scope', 'day(collected_at)']
);

-- Demo Retention Policy (60 days):
-- DELETE FROM iceberg.sti_gold.trend_evidence WHERE collected_at < current_timestamp - INTERVAL '60' DAY;
