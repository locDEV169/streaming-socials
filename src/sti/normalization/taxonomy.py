"""STI-204: Vietnamese diacritic folding, slang preservation, and taxonomy entity/alias builders."""

from __future__ import annotations

import hashlib
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal

from src.sti.normalization.records import normalize_display_name, normalize_tag_key

DEFAULT_TAXONOMY_VERSION = "1.0.0"
DEFAULT_ALGORITHM_VERSION = "1.0.0"


def fold_vietnamese_ascii(text: str) -> str:
    """Fold Vietnamese diacritics (including đ/Đ -> d) to lowercase ASCII."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return (
        unicodedata.normalize("NFKC", stripped).strip().lstrip("#").strip().casefold()
    )


def build_trend_entity(
    canonical_name: str,
    primary_category: str | None = None,
    secondary_tags: list[str] | None = None,
    language: str | None = None,
    taxonomy_version: str = DEFAULT_TAXONOMY_VERSION,
    now_utc: datetime | None = None,
) -> dict:
    """Build a canonical trend_entities record with deterministic trend_id."""
    display = normalize_display_name(canonical_name) or canonical_name
    key = normalize_tag_key(display) or display.casefold()
    ts = now_utc or datetime.now(UTC)
    trend_id = hashlib.sha256(f"{key}|{taxonomy_version}".encode()).hexdigest()
    return {
        "trend_id": trend_id,
        "canonical_name": display,
        "canonical_key": key,
        "primary_category": primary_category,
        "secondary_tags": secondary_tags or [],
        "language": language or "und",
        "taxonomy_version": taxonomy_version,
        "created_at": ts,
        "updated_at": ts,
    }


def build_alias_record(
    raw_alias: str,
    platform: str,
    trend_id: str,
    alias_type: str = "HASHTAG",
    language: str | None = None,
    slang_map: dict[str, str] | None = None,
    confidence: Decimal = Decimal("0.8500"),
    evidence_observation_id: str | None = None,
    algorithm_version: str = DEFAULT_ALGORITHM_VERSION,
    now_utc: datetime | None = None,
) -> dict:
    """Build a trend_aliases record preserving raw_alias (especially slang) and folded keys."""
    norm = normalize_tag_key(raw_alias) or raw_alias.strip().casefold()
    folded = fold_vietnamese_ascii(raw_alias)
    match_method = "SLANG_DICT" if (slang_map and norm in slang_map) else "EXACT"
    alias_id = hashlib.sha256(
        f"{trend_id}|{platform}|{alias_type}|{norm}|{algorithm_version}".encode()
    ).hexdigest()
    return {
        "alias_id": alias_id,
        "trend_id": trend_id,
        "platform": platform,
        "alias_type": alias_type,
        "raw_alias": raw_alias,
        "normalized_alias": norm,
        "ascii_folded_alias": folded,
        "language": language or "und",
        "match_method": match_method,
        "confidence": confidence,
        "evidence_observation_id": evidence_observation_id,
        "algorithm_version": algorithm_version,
        "created_at": now_utc or datetime.now(UTC),
    }
