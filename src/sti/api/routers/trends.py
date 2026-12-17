"""STI-402 & STI-403: Trend overview, detail, history, and evidence endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from src.sti.api.dependencies import safe_trino
from src.sti.api.schemas import ApiMeta, ApiResponse, ObservationWindowOut

router = APIRouter(prefix="/api/v1/trends", tags=["Trends"])

_SORT_SQL = {
    "popularity_score": "s.popularity_score DESC NULLS LAST",
    "growth_score": "s.growth_score DESC NULLS LAST",
    "source_rank": "s.source_rank ASC NULLS LAST",
    "window_end": "s.window_end DESC",
}


@router.get("", response_model=ApiResponse[list[dict]])
def list_trends(
    platform: str | None = Query(default=None),
    market_scope: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    window_start: datetime | None = Query(default=None),  # noqa: B008
    window_end: datetime | None = Query(default=None),  # noqa: B008
    sort: Literal[
        "popularity_score", "growth_score", "source_rank", "window_end"
    ] = Query(default="popularity_score"),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ApiResponse[list[dict]]:
    filters = ["1=1"]
    if platform:
        filters.append(f"s.platform = '{platform.replace(chr(39), '')}'")
    if market_scope:
        filters.append(f"s.market_scope = '{market_scope.replace(chr(39), '')}'")
    if source_type:
        filters.append(f"s.source_type = '{source_type.replace(chr(39), '')}'")
    if stage:
        filters.append(f"s.lifecycle_stage = '{stage.replace(chr(39), '')}'")
    if window_start:
        filters.append(
            f"s.window_start >= TIMESTAMP '{window_start.strftime('%Y-%m-%d %H:%M:%S')}' AT TIME ZONE 'UTC'"
        )
    if window_end:
        filters.append(
            f"s.window_end <= TIMESTAMP '{window_end.strftime('%Y-%m-%d %H:%M:%S')}' AT TIME ZONE 'UTC'"
        )

    where = " AND ".join(filters)
    order_prefix = "" if source_type else "s.source_type ASC, "
    order_by = f"{order_prefix}s.window_end DESC, {_SORT_SQL[sort]}"
    sql = (
        f"SELECT s.*, e.canonical_name, e.primary_category, e.language "
        f"FROM iceberg.sti_gold.trend_snapshots s "
        f"LEFT JOIN iceberg.sti_gold.trend_entities e ON s.trend_id = e.trend_id "
        f"WHERE {where} ORDER BY {order_by} OFFSET {offset} LIMIT {limit}"
    )
    rows = safe_trino(sql, schema="sti_gold")
    freshness = rows[0].get("window_end") if rows else None
    obs_win = (
        ObservationWindowOut(
            start_utc=ApiMeta._parse_trino_utc(rows[0].get("window_start")),
            end_utc=ApiMeta._parse_trino_utc(rows[0].get("window_end")),
        )
        if rows
        else None
    )
    return ApiResponse(
        data=rows,
        meta=ApiMeta(
            total=len(rows),
            limit=limit,
            offset=offset,
            freshness_utc=freshness,
            observation_window=obs_win,
            source_id=rows[0].get("source_id") if rows else None,
            market_scope=market_scope,
            status="ok" if rows else "empty",
        ),
    )


@router.get("/activity", response_model=ApiResponse[list[dict]])
def get_trends_activity(days: int = Query(default=7, ge=1, le=60)) -> ApiResponse[list[dict]]:
    sql = (
        f"SELECT CAST(window_end AS DATE) AS date, platform, COUNT(DISTINCT trend_id) AS trend_count "
        f"FROM iceberg.sti_gold.trend_snapshots "
        f"WHERE window_end >= current_timestamp - INTERVAL '{days}' DAY "
        f"GROUP BY CAST(window_end AS DATE), platform "
        f"ORDER BY date ASC, platform ASC"
    )
    rows = safe_trino(sql, schema="sti_gold")
    return ApiResponse(
        data=rows,
        meta=ApiMeta(total=len(rows), limit=days * 4, offset=0, status="ok" if rows else "empty"),
    )


@router.get("/{trend_id}", response_model=ApiResponse[dict])
def get_trend_detail(trend_id: str) -> ApiResponse[dict]:
    tid = trend_id.replace("'", "")
    entities = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.trend_entities WHERE trend_id = '{tid}' LIMIT 1"
    )
    aliases = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.trend_aliases WHERE trend_id = '{tid}'"
    )
    snapshots = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.trend_snapshots WHERE trend_id = '{tid}' ORDER BY window_end DESC LIMIT 1"
    )
    if not entities and not aliases and not snapshots:
        raise HTTPException(status_code=404, detail="Trend not found")
    return ApiResponse(
        data={
            "entity": entities[0] if entities else None,
            "aliases": aliases,
            "latest_snapshot": snapshots[0] if snapshots else None,
        },
        meta=ApiMeta(total=1, limit=1, offset=0, status="ok"),
    )


@router.get("/{trend_id}/history", response_model=ApiResponse[list[dict]])
def get_trend_history(
    trend_id: str,
    window_start: datetime | None = Query(default=None),  # noqa: B008
    window_end: datetime | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=30, ge=1, le=200),
) -> ApiResponse[list[dict]]:
    tid = trend_id.replace("'", "")
    filters = [f"trend_id = '{tid}'"]
    if window_start:
        filters.append(
            f"window_start >= TIMESTAMP '{window_start.strftime('%Y-%m-%d %H:%M:%S')}' AT TIME ZONE 'UTC'"
        )
    if window_end:
        filters.append(
            f"window_end <= TIMESTAMP '{window_end.strftime('%Y-%m-%d %H:%M:%S')}' AT TIME ZONE 'UTC'"
        )
    where = " AND ".join(filters)
    rows = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.trend_snapshots WHERE {where} ORDER BY window_end DESC LIMIT {limit}"
    )
    freshness = rows[0].get("window_end") if rows else None
    return ApiResponse(
        data=rows,
        meta=ApiMeta(
            total=len(rows),
            limit=limit,
            offset=0,
            freshness_utc=freshness,
            status="ok" if rows else "empty",
        ),
    )


@router.get("/{trend_id}/evidence", response_model=ApiResponse[list[dict]])
def get_trend_evidence(
    trend_id: str,
    market_scope: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
) -> ApiResponse[list[dict]]:
    filters = ["1=1"]
    if market_scope:
        filters.append(f"s.market_scope = '{market_scope.replace(chr(39), '')}'")
    where = " AND ".join(filters)
    sql = (
        f"SELECT s.sighting_id, s.content_id, s.source_id, s.run_id, s.market_scope, s.observed_at, "
        f"c.platform, c.external_content_id, c.canonical_url, c.creator_id, c.caption_text, "
        f"m.views, m.likes, m.comments, m.shares, m.saves, m.captured_at "
        f"FROM iceberg.sti_silver.content_item_sightings s "
        f"LEFT JOIN iceberg.sti_silver.content_items c ON s.content_id = c.content_id "
        f"LEFT JOIN iceberg.sti_silver.content_metric_snapshots m "
        f"  ON s.content_id = m.content_id AND s.run_id = m.run_id AND s.market_scope = m.market_scope "
        f"WHERE {where} ORDER BY s.collected_at DESC LIMIT {limit}"
    )
    rows = safe_trino(sql, schema="sti_silver")
    return ApiResponse(
        data=rows,
        meta=ApiMeta(
            total=len(rows),
            limit=limit,
            offset=0,
            market_scope=market_scope,
            status="ok" if rows else "empty",
        ),
    )
