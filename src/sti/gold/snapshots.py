"""STI-205: Gold trend_snapshots deterministic builder and truncation-safe merge."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

DEFAULT_TRANSFORM_VERSION = "1.0.0"


def build_trend_snapshot_id(
    source_id: str,
    market_scope: str,
    window_start: datetime,
    window_end: datetime,
    trend_id: str,
) -> str:
    """Build deterministic trend_snapshot_id from the locked 5-column grain."""
    raw = (
        f"{source_id}|{market_scope}|{window_start.astimezone(UTC).isoformat()}"
        f"|{window_end.astimezone(UTC).isoformat()}|{trend_id}"
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def build_trend_snapshot(
    *,
    trend_id: str,
    source_id: str,
    market_scope: str,
    window_start: datetime,
    window_end: datetime,
    platform: str,
    source_type: str,
    run_ids: list[str],
    observation_count: int,
    content_count: int = 0,
    creator_count: int = 0,
    source_observation_id: str | None = None,
    source_rank: int | None = None,
    source_confidence: Decimal | None = None,
    is_truncated: bool = False,
    transform_version: str = DEFAULT_TRANSFORM_VERSION,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build a Gold trend_snapshots record."""
    ts = now_utc or datetime.now(UTC)
    return {
        "trend_snapshot_id": build_trend_snapshot_id(
            source_id, market_scope, window_start, window_end, trend_id
        ),
        "trend_id": trend_id,
        "source_id": source_id,
        "market_scope": market_scope,
        "window_start": window_start.astimezone(UTC),
        "window_end": window_end.astimezone(UTC),
        "platform": platform,
        "source_type": source_type,
        "source_observation_id": source_observation_id,
        "observation_count": observation_count,
        "content_count": content_count,
        "creator_count": creator_count,
        "source_rank": source_rank,
        "popularity_score": None,
        "growth_score": None,
        "lifecycle_stage": None,
        "score_components": None,
        "source_confidence": source_confidence,
        "run_ids": list(dict.fromkeys(run_ids)),
        "is_truncated": is_truncated,
        "transform_version": transform_version,
        "created_at": ts,
        "updated_at": ts,
    }


def merge_trend_snapshots(
    existing_by_id: dict[str, dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Idempotently merge snapshots; is_truncated=True never overwrites a last-good snapshot."""
    merged = dict(existing_by_id)
    for snap in incoming:
        sid = snap["trend_snapshot_id"]
        prev = merged.get(sid)
        if prev is not None and not prev["is_truncated"] and snap["is_truncated"]:
            continue
        if prev is not None:
            combined_runs = list(dict.fromkeys([*prev["run_ids"], *snap["run_ids"]]))
            snap = {**snap, "run_ids": combined_runs, "created_at": prev["created_at"]}
        merged[sid] = snap
    return merged
