"""STI-502: 60-day Iceberg retention, compaction, and query latency/cost guardrails."""

from __future__ import annotations

import time
from typing import Any

from src.sti.api.trino_client import query_trino
from src.sti.intelligence.alerts import create_alert

_RETENTION_TARGETS: tuple[tuple[str, str], ...] = (
    ("iceberg.sti_silver.trend_observations", "collected_at"),
    ("iceberg.sti_silver.content_item_sightings", "collected_at"),
    ("iceberg.sti_silver.content_metric_snapshots", "collected_at"),
    ("iceberg.sti_silver.quarantine_records", "quarantined_at"),
    ("iceberg.sti_gold.trend_evidence", "collected_at"),
    ("iceberg.sti_gold.trend_snapshots", "window_start"),
)


def build_retention_sql(retention_days: int = 60) -> list[str]:
    """Generate 60-day retention DELETE statements for derived Silver/Gold tables."""
    return [
        f"DELETE FROM {table} WHERE {col} < current_timestamp - INTERVAL '{retention_days}' DAY"
        for table, col in _RETENTION_TARGETS
    ]


def build_compaction_sql() -> list[str]:
    """Generate Iceberg optimize (compaction) statements for main query tables."""
    return [
        "ALTER TABLE iceberg.sti_silver.trend_observations EXECUTE optimize",
        "ALTER TABLE iceberg.sti_gold.trend_snapshots EXECUTE optimize",
    ]


def measure_query_latency(
    sql: str,
    *,
    schema: str = "sti_gold",
    threshold_ms: float = 2000.0,
    window_bucket: str = "2026-12-17",
) -> dict[str, Any]:
    """Measure Trino query latency and emit a data-health alert if above threshold."""
    t0 = time.perf_counter()
    rows = query_trino(sql, schema=schema)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    alert: dict[str, Any] | None = None
    if elapsed_ms > threshold_ms:
        alert = create_alert(
            alert_type="QUERY_LATENCY_EXCEEDED",
            subject_id=schema,
            window_bucket=window_bucket,
            severity="WARNING",
            message=f"Trino query took {elapsed_ms}ms (threshold {threshold_ms}ms)",
            evidence_ids=[f"latency:{elapsed_ms}ms"],
        )
    return {"elapsed_ms": elapsed_ms, "row_count": len(rows), "alert": alert}
