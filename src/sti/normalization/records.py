"""STI-201: Record, Unicode, hashtag/alias, and UTC timestamp normalization."""

from __future__ import annotations

import unicodedata
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from src.sti.adapters.instagram import build_observation_id, canonical_external_id
from src.sti.contracts.control_plane import CanonicalRunContract, MarketConfidence

_CONFIDENCE_QUANT = Decimal("0.0001")
_CONFIDENCE_MIN = Decimal("0.0000")
_CONFIDENCE_MAX = Decimal("1.0000")

_ENUM_TO_CONFIDENCE: dict[MarketConfidence, Decimal] = {
    MarketConfidence.HIGH: Decimal("0.8500"),
    MarketConfidence.MEDIUM: Decimal("0.6000"),
    MarketConfidence.LOW: Decimal("0.2500"),
    MarketConfidence.UNKNOWN: Decimal("0.0000"),
}


def normalize_display_name(
    raw_display_name: str | None, fallback: str | None = None
) -> str | None:
    """Normalize display name with NFC, falling back if missing/blank."""
    candidate = (
        raw_display_name
        if (raw_display_name is not None and raw_display_name.strip())
        else fallback
    )
    if candidate is None or not str(candidate).strip():
        return None
    return unicodedata.normalize("NFC", str(candidate).strip())


def normalize_tag_key(raw_value: str | None) -> str | None:
    """Normalize hashtag/alias key using NFKC, stripping leading '#', and casefolding."""
    if raw_value is None:
        return None
    cleaned = unicodedata.normalize("NFKC", str(raw_value)).strip().lstrip("#").strip()
    if not cleaned:
        return None
    return cleaned.casefold()


def parse_utc_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601 timestamp into timezone-aware UTC datetime; reject naive datetimes."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    else:
        raise ValueError(f"Unsupported timestamp type: {type(value).__name__}")  # noqa: TRY004

    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Naive timestamps without timezone offset are not allowed.")
    return dt.astimezone(UTC)


def normalize_market_confidence(value: Any) -> Decimal:
    """Normalize market_confidence to NUMERIC(5,4) in [0.0000, 1.0000]."""
    if isinstance(value, MarketConfidence):
        return _ENUM_TO_CONFIDENCE[value]
    try:
        dec = Decimal(str(value)).quantize(_CONFIDENCE_QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid market_confidence value: {value!r}") from exc
    if dec < _CONFIDENCE_MIN or dec > _CONFIDENCE_MAX:
        raise ValueError(
            f"market_confidence must be between 0.0000 and 1.0000, got {dec}"
        )
    return dec


def normalize_observation_record(
    item: dict[str, Any],
    run_contract: CanonicalRunContract,
    snapshot_id: str,
    collected_at_utc: datetime | None = None,
    market_confidence_override: Any = None,
) -> dict[str, Any]:
    """Normalize a raw adapter item into a Silver-ready observation record."""
    collected = parse_utc_timestamp(collected_at_utc) or datetime.now(UTC)
    raw_scraped = (
        item.get("scraped_at") if "scraped_at" in item else item.get("scrapedAt")
    )
    observed = (
        parse_utc_timestamp(raw_scraped) or run_contract.observation_window.end_utc
    )

    raw_keyword = item.get("keyword") or item.get("name") or item.get("caption")
    raw_display = (
        item.get("display_name") if "display_name" in item else item.get("displayName")
    )

    conf_input = (
        market_confidence_override
        if market_confidence_override is not None
        else run_contract.market_confidence
    )

    return {
        "observation_id": build_observation_id(
            snapshot_id, run_contract.source_id, item
        ),
        "canonical_external_id": canonical_external_id(item),
        "raw_keyword": raw_keyword,
        "raw_display_name": raw_display,
        "display_name": normalize_display_name(raw_display, fallback=raw_keyword),
        "canonical_tag": normalize_tag_key(raw_keyword or raw_display),
        "collected_at_utc": collected,
        "observed_at_utc": observed,
        "observation_window_start_utc": run_contract.observation_window.start_utc,
        "observation_window_end_utc": run_contract.observation_window.end_utc,
        "run_id": str(run_contract.run_id),
        "source_id": run_contract.source_id,
        "market_scope": run_contract.market_scope.value,
        "market_confidence": normalize_market_confidence(conf_input),
    }
