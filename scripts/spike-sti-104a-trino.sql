-- STI-104A: Verify Trino + Supabase Analytics Bucket (Iceberg Parquet)
CREATE SCHEMA IF NOT EXISTS iceberg.sti_spike;

CREATE TABLE IF NOT EXISTS iceberg.sti_spike.test_trends (
    id VARCHAR,
    dt DATE
) WITH (
    format = 'PARQUET'
);

INSERT INTO iceberg.sti_spike.test_trends
VALUES ('t1', DATE '2026-12-09');

SELECT id, dt
FROM iceberg.sti_spike.test_trends;

-- Cleanup after verification
DROP TABLE IF EXISTS iceberg.sti_spike.test_trends;
DROP SCHEMA IF EXISTS iceberg.sti_spike;
