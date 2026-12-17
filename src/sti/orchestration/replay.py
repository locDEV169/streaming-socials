"""STI-501: Bounded, idempotent replay/backfill and schema/transform version evolution."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from src.sti.gold.snapshots import build_trend_snapshot, merge_trend_snapshots


def build_replay_windows(
    window_start: datetime,
    window_end: datetime,
    *,
    step_hours: int = 24,
    max_windows: int = 7,
) -> list[tuple[datetime, datetime]]:
    """Split a replay range into bounded UTC windows to cap concurrency and cost."""
    start = window_start.astimezone(UTC)
    end = window_end.astimezone(UTC)
    if end <= start:
        raise ValueError("window_end must be after window_start")

    step = timedelta(hours=step_hours)
    windows: list[tuple[datetime, datetime]] = []
    curr = start
    while curr < end and len(windows) < max_windows:
        nxt = min(curr + step, end)
        windows.append((curr, nxt))
        curr = nxt
    return windows


def plan_replay_batch(
    *,
    source_id: str,
    window_start: datetime,
    window_end: datetime,
    transform_version: str,
    max_windows: int = 7,
    backfill_enrichment: bool = False,
    enrichment_config_version: str | None = None,
) -> dict[str, Any]:
    """Create a deterministic, bounded replay plan."""
    windows = build_replay_windows(window_start, window_end, max_windows=max_windows)
    replay_id = hashlib.sha256(
        f"{source_id}|{window_start.isoformat()}|{window_end.isoformat()}|{transform_version}".encode()
    ).hexdigest()
    return {
        "replay_id": replay_id,
        "source_id": source_id,
        "windows": windows,
        "window_count": len(windows),
        "transform_version": transform_version,
        "backfill_enrichment": backfill_enrichment,
        "enrichment_config_version": enrichment_config_version,
    }


def replay_gold_snapshots(
    existing_by_id: dict[str, dict[str, Any]],
    silver_observations: list[dict[str, Any]],
    *,
    transform_version: str,
) -> dict[str, dict[str, Any]]:
    """Idempotently rebuild Gold trend_snapshots from Silver observations without touching Bronze."""
    rebuilt = [
        build_trend_snapshot(
            trend_id=obs["trend_id"],
            source_id=obs["source_id"],
            market_scope=obs["market_scope"],
            window_start=obs["observation_window_start_utc"],
            window_end=obs["observation_window_end_utc"],
            platform=obs.get("platform", "instagram"),
            source_type=obs.get("source_type", "TREND_FEED"),
            run_ids=[obs["run_id"]],
            observation_count=obs.get("observation_count", 1),
            content_count=obs.get("content_count", 0),
            creator_count=obs.get("creator_count", 0),
            source_rank=obs.get("source_rank"),
            is_truncated=bool(obs.get("is_truncated", False)),
            transform_version=transform_version,
        )
        for obs in silver_observations
    ]
    return merge_trend_snapshots(existing_by_id, rebuilt)
