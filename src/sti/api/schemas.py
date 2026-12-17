"""STI-401: Standard Data API response contracts (no raw Bronze payloads or secrets)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field, field_validator

T = TypeVar("T")


class ObservationWindowOut(BaseModel):
    start_utc: datetime | None = None
    end_utc: datetime | None = None


class ApiMeta(BaseModel):
    total: int = 0
    limit: int = 50
    offset: int = 0
    freshness_utc: datetime | None = None
    observation_window: ObservationWindowOut | None = None
    source_id: str | None = None
    market_scope: str | None = None
    market_confidence: Decimal | None = Field(
        default=None, ge=Decimal(0), le=Decimal("1")
    )
    is_truncated: bool = False
    status: str = "ok"  # ok | empty | stale | partial

    @field_validator("freshness_utc", mode="before")
    @classmethod
    def _parse_trino_utc(cls, v: Any) -> Any:
        if isinstance(v, str) and v.endswith(" UTC"):
            return v[:-4].replace(" ", "T") + "+00:00"
        return v


class ApiResponse(BaseModel, Generic[T]):
    data: T
    meta: ApiMeta


class TrendSnapshotOut(BaseModel):
    trend_snapshot_id: str
    trend_id: str
    source_id: str
    market_scope: str
    window_start: datetime
    window_end: datetime
    platform: str
    source_type: str
    observation_count: int
    content_count: int
    creator_count: int
    source_rank: int | None = None
    popularity_score: Decimal | None = None
    growth_score: Decimal | None = None
    lifecycle_stage: str | None = None
    is_truncated: bool = False
    transform_version: str
