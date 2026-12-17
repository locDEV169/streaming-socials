"""STI-302: Creator, hashtag, and sound enrichment with budget and maxItems guards."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from src.sti.normalization.records import normalize_tag_key

DEFAULT_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True)
class EntityEnrichmentResult:
    creators: list[dict[str, Any]]
    hashtags: list[dict[str, Any]]
    sounds: list[dict[str, Any]]
    is_truncated: bool
    truncation_reason: str | None


def is_enrichment_allowed(global_enabled: bool, source_enabled: bool) -> bool:
    """Enrichment runs only when both global kill-switch and source_config flag are True."""
    return bool(global_enabled and source_enabled)


def enrich_entities(
    raw_entities: list[dict[str, Any]],
    *,
    platform: str,
    source_id: str,
    run_id: str,
    market_scope: str,
    max_items: int = 20,
    spend_cap: Decimal | None = None,
    estimated_cost: Decimal | None = None,
    collected_at_utc: datetime | None = None,
) -> EntityEnrichmentResult:
    """Normalize creator/hashtag/sound entities while enforcing max_items and spend_cap."""
    now_utc = collected_at_utc or datetime.now(UTC)
    if (
        spend_cap is not None
        and estimated_cost is not None
        and estimated_cost > spend_cap
    ):
        return EntityEnrichmentResult(
            creators=[],
            hashtags=[],
            sounds=[],
            is_truncated=True,
            truncation_reason="ENRICHMENT_SPEND_CAP_EXCEEDED",
        )

    is_truncated = len(raw_entities) > max_items
    bounded = raw_entities[:max_items]

    creators: list[dict[str, Any]] = []
    hashtags: list[dict[str, Any]] = []
    sounds: list[dict[str, Any]] = []

    for ent in bounded:
        kind = str(ent.get("entity_type") or "creator").lower()
        if kind == "creator":
            ext_id = str(
                ent.get("external_creator_id")
                or ent.get("id")
                or ent.get("username")
                or ""
            )
            creators.append(
                {
                    "creator_id": hashlib.sha256(
                        f"{platform}|creator|{ext_id}".encode()
                    ).hexdigest(),
                    "platform": platform,
                    "external_creator_id": ext_id,
                    "handle": ent.get("username") or ent.get("handle"),
                    "followers_count": ent.get("followers_count"),
                    "posts_count": ent.get("posts_count"),
                    "is_verified": ent.get("is_verified"),
                    "source_id": source_id,
                    "run_id": run_id,
                    "market_scope": market_scope,
                    "captured_at": now_utc,
                    "schema_version": DEFAULT_SCHEMA_VERSION,
                }
            )
        elif kind == "hashtag":
            raw_tag = str(ent.get("tag") or ent.get("name") or "")
            canon = normalize_tag_key(raw_tag) or raw_tag.casefold()
            hashtags.append(
                {
                    "hashtag_id": hashlib.sha256(
                        f"{platform}|hashtag|{canon}".encode()
                    ).hexdigest(),
                    "platform": platform,
                    "raw_tag": raw_tag,
                    "canonical_tag": canon,
                    "posts_count": ent.get("posts_count"),
                    "source_id": source_id,
                    "run_id": run_id,
                    "market_scope": market_scope,
                    "captured_at": now_utc,
                    "schema_version": DEFAULT_SCHEMA_VERSION,
                }
            )
        elif kind == "sound":
            ext_id = str(ent.get("external_sound_id") or ent.get("id") or "")
            sounds.append(
                {
                    "sound_id": hashlib.sha256(
                        f"{platform}|sound|{ext_id}".encode()
                    ).hexdigest(),
                    "platform": platform,
                    "external_sound_id": ext_id,
                    "title": ent.get("title"),
                    "artist": ent.get("artist"),
                    "usage_count": ent.get("usage_count"),
                    "source_id": source_id,
                    "run_id": run_id,
                    "market_scope": market_scope,
                    "captured_at": now_utc,
                    "schema_version": DEFAULT_SCHEMA_VERSION,
                }
            )

    return EntityEnrichmentResult(
        creators=creators,
        hashtags=hashtags,
        sounds=sounds,
        is_truncated=is_truncated,
        truncation_reason="ENRICHMENT_MAX_ITEMS_REACHED" if is_truncated else None,
    )
