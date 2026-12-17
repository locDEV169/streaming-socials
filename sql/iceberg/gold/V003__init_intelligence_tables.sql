-- STI-303 & STI-304: Iceberg Gold Intelligence Tables (trend_relationships & opportunity_candidates)

CREATE TABLE IF NOT EXISTS iceberg.sti_gold.trend_relationships (
    relationship_id VARCHAR NOT NULL,
    from_trend_id VARCHAR NOT NULL,
    to_trend_id VARCHAR NOT NULL,
    relationship_type VARCHAR NOT NULL,
    platform_scope VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    match_method VARCHAR NOT NULL,
    confidence DECIMAL(5, 4) NOT NULL,
    evidence_ids ARRAY(VARCHAR) NOT NULL,
    algorithm_version VARCHAR NOT NULL,
    observed_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET'
);

CREATE TABLE IF NOT EXISTS iceberg.sti_gold.opportunity_candidates (
    candidate_id VARCHAR NOT NULL,
    global_trend_id VARCHAR NOT NULL,
    vn_trend_id VARCHAR,
    target_market VARCHAR NOT NULL,
    window_start TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    window_end TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    candidate_status VARCHAR NOT NULL,
    score_components VARCHAR,
    evidence_ids ARRAY(VARCHAR) NOT NULL,
    transform_version VARCHAR NOT NULL,
    created_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET'
);

CREATE TABLE IF NOT EXISTS iceberg.sti_gold.ai_insights (
    insight_id VARCHAR NOT NULL,
    trend_id VARCHAR,
    platform VARCHAR NOT NULL,
    market_scope VARCHAR NOT NULL,
    insight_type VARCHAR NOT NULL,
    window_start TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    window_end TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    provider VARCHAR NOT NULL,
    model VARCHAR NOT NULL,
    prompt_version VARCHAR NOT NULL,
    evidence_ids ARRAY(VARCHAR) NOT NULL,
    confidence DECIMAL(5, 4),
    status VARCHAR NOT NULL,
    result_json VARCHAR NOT NULL,
    generated_at TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    run_id VARCHAR NOT NULL
)
WITH (
    format = 'PARQUET'
);
