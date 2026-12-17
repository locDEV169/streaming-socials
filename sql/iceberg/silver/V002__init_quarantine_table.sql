-- STI-203: Iceberg Silver Quarantine Table (Trino + Iceberg REST Catalog)
-- Retention policy (Demo): 60 days.
-- Deduplication: MERGE INTO by deterministic quarantine_id.

CREATE TABLE IF NOT EXISTS iceberg.sti_silver.quarantine_records (
    quarantine_id VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL,
    target_table VARCHAR NOT NULL,
    rule_codes VARCHAR NOT NULL,
    error_messages VARCHAR NOT NULL,
    raw_payload_json VARCHAR NOT NULL,
    quarantined_at TIMESTAMP(6) WITH TIME ZONE NOT NULL
)
WITH (
    format = 'PARQUET',
    partitioning = ARRAY['day(quarantined_at)']
);

-- Demo Retention Policy (60 days):
-- DELETE FROM iceberg.sti_silver.quarantine_records WHERE quarantined_at < current_timestamp - INTERVAL '60' DAY;
