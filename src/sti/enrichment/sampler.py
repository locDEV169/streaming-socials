"""STI-301: Bounded enrichment sampling, content_items deduplication, and market-scoped sightings/metrics."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from src.sti.adapters.instagram import canonical_external_id

DEFAULT_SCHEMA_VERSION = "1.0.0"
DEFAULT_IDENTITY_ALGO_VERSION = "1.0.0"


@dataclass(frozen=True)
class EnrichmentSampleResult:
    content_items: list[dict[str, Any]]
    sightings: list[dict[str, Any]]
    metric_snapshots: list[dict[str, Any]]
    is_truncated: bool
    truncation_reason: str | None


def select_top_trends(
    observations: list[dict[str, Any]], top_n: int = 10
) -> list[dict[str, Any]]:
    """Select top N trends sorted by source_rank ASC (nulls last), then reported_count DESC."""
    return sorted(
        observations,
        key=lambda o: (
            o.get("source_rank") is None,
            o.get("source_rank") if o.get("source_rank") is not None else 0,
            -(o.get("reported_count") or 0),
        ),
    )[:top_n]


def build_content_id(platform: str, external_content_id: str) -> str:
    """Build deterministic content_id from (platform, external_content_id)."""
    return hashlib.sha256(f"{platform}|{external_content_id}".encode()).hexdigest()


def extract_content_records(
    posts: list[dict[str, Any]],
    *,
    platform: str,
    source_id: str,
    run_id: str,
    source_config_id: str,
    market_scope: str,
    source_type: str,
    sample_size_per_trend: int = 3,
    seed_term_id: str | None = None,
    collected_at_utc: datetime | None = None,
) -> EnrichmentSampleResult:
    """Sample bounded posts, deduplicate content_items, and emit market-scoped sightings & metrics."""
    now_utc = collected_at_utc or datetime.now(UTC)
    is_truncated = len(posts) > sample_size_per_trend
    sampled = posts[:sample_size_per_trend]

    items_by_id: dict[str, dict[str, Any]] = {}
    sightings: list[dict[str, Any]] = []
    metric_snapshots: list[dict[str, Any]] = []

    for pos, post in enumerate(sampled):
        ext_id = canonical_external_id(post)
        content_id = build_content_id(platform, ext_id)

        if content_id not in items_by_id:
            items_by_id[content_id] = {
                "content_id": content_id,
                "platform": platform,
                "external_content_id": ext_id,
                "identity_method": "EXTERNAL_ID_OR_URL",
                "identity_algorithm_version": DEFAULT_IDENTITY_ALGO_VERSION,
                "content_type": post.get("type") or post.get("content_type"),
                "canonical_url": post.get("url") or post.get("postUrl"),
                "creator_id": post.get("ownerId") or post.get("creator_id"),
                "caption_text": post.get("caption"),
                "language": post.get("language"),
                "published_at": post.get("published_at"),
                "first_seen_at": now_utc,
                "last_seen_at": now_utc,
                "schema_version": DEFAULT_SCHEMA_VERSION,
            }
        else:
            items_by_id[content_id]["last_seen_at"] = now_utc

        sighting_id = hashlib.sha256(
            f"{content_id}|{source_id}|{run_id}|{market_scope}|{seed_term_id or ''}|{pos}".encode()
        ).hexdigest()
        sightings.append(
            {
                "sighting_id": sighting_id,
                "content_id": content_id,
                "source_id": source_id,
                "run_id": run_id,
                "source_config_id": source_config_id,
                "platform": platform,
                "market_scope": market_scope,
                "source_type": source_type,
                "seed_set_id": post.get("seed_set_id"),
                "seed_term_id": seed_term_id,
                "source_rank": post.get("rank"),
                "returned_position": pos,
                "observed_at": post.get("observed_at") or now_utc,
                "collected_at": now_utc,
                "schema_version": DEFAULT_SCHEMA_VERSION,
            }
        )

        metric_snapshot_id = hashlib.sha256(
            f"{content_id}|{source_id}|{run_id}|{market_scope}|{now_utc.isoformat()}".encode()
        ).hexdigest()
        metric_snapshots.append(
            {
                "metric_snapshot_id": metric_snapshot_id,
                "content_id": content_id,
                "source_id": source_id,
                "run_id": run_id,
                "market_scope": market_scope,
                "views": post.get("views"),
                "likes": post.get("likes"),
                "comments": post.get("comments"),
                "shares": post.get("shares"),
                "saves": post.get("saves"),
                "captured_at": now_utc,
                "collected_at": now_utc,
                "schema_version": DEFAULT_SCHEMA_VERSION,
            }
        )

    return EnrichmentSampleResult(
        content_items=list(items_by_id.values()),
        sightings=sightings,
        metric_snapshots=metric_snapshots,
        is_truncated=is_truncated,
        truncation_reason="ENRICHMENT_SAMPLE_LIMIT_REACHED" if is_truncated else None,
    )
