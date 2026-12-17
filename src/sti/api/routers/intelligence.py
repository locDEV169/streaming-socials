"""STI-403: Cross-platform relationships and Global->VN opportunity endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from src.sti.api.dependencies import safe_trino
from src.sti.api.schemas import ApiMeta, ApiResponse

router = APIRouter(prefix="/api/v1", tags=["Intelligence"])


@router.get("/relationships", response_model=ApiResponse[list[dict]])
def list_relationships(
    relationship_type: str | None = Query(default=None),
    market_scope: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
) -> ApiResponse[list[dict]]:
    filters = ["1=1"]
    if relationship_type:
        filters.append(
            f"relationship_type = '{relationship_type.replace(chr(39), '')}'"
        )
    if market_scope:
        filters.append(f"market_scope = '{market_scope.replace(chr(39), '')}'")
    where = " AND ".join(filters)
    rows = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.trend_relationships WHERE {where} ORDER BY observed_at DESC LIMIT {limit}"
    )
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


@router.get("/opportunities", response_model=ApiResponse[list[dict]])
def list_opportunities(
    candidate_status: str | None = Query(default=None),
    target_market: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
) -> ApiResponse[list[dict]]:
    filters = ["1=1"]
    if candidate_status:
        filters.append(f"candidate_status = '{candidate_status.replace(chr(39), '')}'")
    if target_market:
        filters.append(f"target_market = '{target_market.replace(chr(39), '')}'")
    where = " AND ".join(filters)
    rows = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.opportunity_candidates WHERE {where} ORDER BY created_at DESC LIMIT {limit}"
    )
    return ApiResponse(
        data=rows,
        meta=ApiMeta(
            total=len(rows),
            limit=limit,
            offset=0,
            market_scope=target_market,
            status="ok" if rows else "empty",
        ),
    )


@router.get("/insights", response_model=ApiResponse[list[dict]])
def list_insights(
    trend_id: str | None = Query(default=None),
    market_scope: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
) -> ApiResponse[list[dict]]:
    filters = ["1=1"]
    if trend_id:
        filters.append(f"trend_id = '{trend_id.replace(chr(39), '')}'")
    if market_scope:
        filters.append(f"market_scope = '{market_scope.replace(chr(39), '')}'")
    where = " AND ".join(filters)
    rows = safe_trino(
        f"SELECT * FROM iceberg.sti_gold.ai_insights WHERE {where} ORDER BY generated_at DESC LIMIT {limit}"
    )
    return ApiResponse(
        data=rows,
        meta=ApiMeta(total=len(rows), limit=limit, offset=0, market_scope=market_scope, status="ok" if rows else "empty"),
    )
