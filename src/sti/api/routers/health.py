"""STI-404: Health and collection runs endpoints with sanitized errors."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Query

from src.sti.api.dependencies import safe_trino
from src.sti.api.schemas import ApiMeta, ApiResponse
from src.sti.api.trino_client import query_trino

router = APIRouter(prefix="/api/v1", tags=["Health & Runs"])


def _check_postgres() -> bool | None:
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        return None
    try:
        import psycopg  # type: ignore[import-not-found]

        with psycopg.connect(dsn, connect_timeout=5) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@router.get("/health")
def health() -> dict[str, Any]:
    try:
        query_trino("SELECT 1", schema="sti_gold", timeout_seconds=5)
        trino_ok = True
    except Exception:
        trino_ok = False

    pg_ok = _check_postgres()
    overall = "ok" if (trino_ok and (pg_ok is None or pg_ok)) else "degraded"
    return {"status": overall, "trino": trino_ok, "postgres_control_plane": pg_ok}


@router.get("/runs", response_model=ApiResponse[list[dict]])
def list_runs(limit: int = Query(default=20, ge=1, le=100)) -> ApiResponse[list[dict]]:
    dsn = os.getenv("DATABASE_URL", "").strip()
    if dsn:
        try:
            import psycopg  # type: ignore[import-not-found]
            from psycopg.rows import dict_row  # type: ignore[import-not-found]

            with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
                rows = conn.execute(
                    """
                    SELECT run_id::text, source_config_id::text, run_kind,
                           execution_status, result_state, completeness_state,
                           is_truncated, items_fetched, items_written,
                           started_at, finished_at, scheduled_at
                    FROM sti_control.collection_runs
                    ORDER BY scheduled_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                ).fetchall()
            return ApiResponse(
                data=list(rows),
                meta=ApiMeta(
                    total=len(rows),
                    limit=limit,
                    offset=0,
                    status="ok" if rows else "empty",
                ),
            )
        except Exception:
            pass

    rows = safe_trino(
        f"SELECT run_id, source_id, market_scope, COUNT(*) AS observation_count, MAX(collected_at) AS last_collected_at "
        f"FROM iceberg.sti_silver.trend_observations GROUP BY run_id, source_id, market_scope "
        f"ORDER BY last_collected_at DESC LIMIT {limit}",
        schema="sti_silver",
    )
    return ApiResponse(
        data=rows,
        meta=ApiMeta(
            total=len(rows), limit=limit, offset=0, status="ok" if rows else "empty"
        ),
    )
