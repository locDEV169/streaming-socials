-- STI-202: Iceberg Silver Schema & Snapshot Keys (Trino + Iceberg REST Catalog)
-- Schema version: 1.0.0
-- Retention policy (Demo): 60 days for Silver observation/sighting/metric tables.

CREATE SCHEMA IF NOT EXISTS iceberg.sti_silver;

-- 1. trend_observations
-- Grain: (snapshot_id, source_id, canonical_external_id) -> deterministic observation_id (excludes section & rank)
CREATE TABLE IF NOT EXISTS iceberg.sti_silver.trend_observations (
    observation_id VARCHAR NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    canonical_external_id VARCHAR NOT NULL,
    platform VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    market_confidence DECIMAL(5, 4) NOT NULL,
    source_type VARCHAR NOT NULL,
    source_rank INTEGER,
    raw_keyword VARCHAR,
    raw_display_name VARCHAR,
    display_name VARCHAR,
    canonical_tag VARCHAR,
    reported_count BIGINT,
    count_unit VARCHAR,
    metrics_json VARCHAR,
    observed_at TIMESTAMP(6) WITH TIME ZONE,
    collected_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    observation_window_start TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    observation_window_end TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    raw_object_key VARCHAR,
    raw_record_index INTEGER,
    schema_version VARCHAR NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['market_scope', 'day(collected_at)']
);

-- 2. content_items
-- Grain: 1 public post/Reel/video identity per platform (no source_id or market_scope)
CREATE TABLE IF NOT EXISTS iceberg.sti_silver.content_items (
    content_id VARCHAR NOT NULL,
    platform VARCHAR NOT NULL,
    external_content_id VARCHAR,
    identity_method VARCHAR NOT NULL,
    identity_algorithm_version VARCHAR NOT NULL,
    content_type VARCHAR,
    canonical_url VARCHAR,
    creator_id VARCHAR,
    caption_text VARCHAR,
    language VARCHAR,
    published_at TIMESTAMP(6) WITH TIME ZONE,
    first_seen_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    last_seen_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    schema_version VARCHAR NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['platform']
);

-- 3. content_item_sightings
-- Grain: (content_id, source_id, run_id, market_scope, seed_term_id)
CREATE TABLE IF NOT EXISTS iceberg.sti_silver.content_item_sightings (
    sighting_id VARCHAR NOT NULL,
    content_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_config_id VARCHAR NOT NULL,
    platform VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    source_type VARCHAR NOT NULL,
    seed_set_id VARCHAR,
    seed_term_id VARCHAR,
    source_rank INTEGER,
    returned_position INTEGER,
    observed_at TIMESTAMP(6) WITH TIME ZONE,
    collected_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    raw_object_key VARCHAR,
    raw_record_index INTEGER,
    schema_version VARCHAR NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['market_scope', 'day(collected_at)']
);

-- 4. content_metric_snapshots
-- Grain: (content_id, source_id, run_id, market_scope, captured_at)
-- Missing metrics MUST remain NULL (never defaulted to 0).
CREATE TABLE IF NOT EXISTS iceberg.sti_silver.content_metric_snapshots (
    metric_snapshot_id VARCHAR NOT NULL,
    content_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    views BIGINT,
    likes BIGINT,
    comments BIGINT,
    shares BIGINT,
    saves BIGINT,
    captured_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    collected_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    schema_version VARCHAR NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['market_scope', 'day(collected_at)']
);

-- 5. Demo Retention Policy (60 days)
-- Scheduled cleanup job (run daily):
-- DELETE FROM iceberg.sti_silver.trend_observations WHERE collected_at < current_timestamp - INTERVAL '60' DAY;
-- DELETE FROM iceberg.sti_silver.content_item_sightings WHERE collected_at < current_timestamp - INTERVAL '60' DAY;
-- DELETE FROM iceberg.sti_silver.content_metric_snapshots WHERE collected_at < current_timestamp - INTERVAL '60' DAY;
