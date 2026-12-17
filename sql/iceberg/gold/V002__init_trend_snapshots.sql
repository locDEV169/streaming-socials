-- STI-205: Iceberg Gold trend_snapshots (Trino + Iceberg REST Catalog)
-- Grain: (source_id, market_scope, window_start, window_end, trend_id)
-- Retention policy (Demo): 60 days.
-- Idempotency: MERGE INTO by grain; is_truncated = true MUST NOT overwrite last-good snapshot.

CREATE TABLE IF NOT EXISTS iceberg.sti_gold.trend_snapshots (
    trend_snapshot_id VARCHAR NOT NULL,
    trend_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    window_start TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    window_end TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    platform VARCHAR NOT NULL,
    source_type VARCHAR NOT NULL,
    source_observation_id VARCHAR,
    observation_count BIGINT NOT NULL,
    content_count BIGINT NOT NULL,
    creator_count BIGINT NOT NULL,
    source_rank INTEGER,
    popularity_score DECIMAL(10, 4),
    growth_score DECIMAL(10, 4),
    lifecycle_stage VARCHAR,
    score_components VARCHAR,
    source_confidence DECIMAL(5, 4),
    run_ids ARRAY(VARCHAR) NOT NULL,
    is_truncated BOOLEAN NOT NULL,
    transform_version VARCHAR NOT NULL,
    created_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['market_scope', 'day(window_start)']
);

-- Demo Retention Policy (60 days):
-- DELETE FROM iceberg.sti_gold.trend_snapshots WHERE window_start < current_timestamp - INTERVAL '60' DAY;
