"""STI-303: Cross-platform and entity relationship matching without blind spelling merges."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

DEFAULT_ALGORITHM_VERSION = "1.0.0"
AUTO_MERGE_CONFIDENCE_THRESHOLD = Decimal("0.7500")


def build_trend_relationship(
    *,
    from_trend_id: str,
    to_trend_id: str,
    relationship_type: str,
    platform_scope: str,
    market_scope: str,
    match_method: str,
    confidence: Decimal,
    evidence_ids: list[str],
    algorithm_version: str = DEFAULT_ALGORITHM_VERSION,
    observed_at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build a trend_relationships record; downgrades spelling-only or low-confidence matches."""
    if (
        not evidence_ids
        or confidence < AUTO_MERGE_CONFIDENCE_THRESHOLD
        or match_method == "SPELLING_ONLY"
    ):
        effective_type = "UNCERTAIN_CANDIDATE"
    else:
        effective_type = relationship_type

    rel_id = hashlib.sha256(
        f"{from_trend_id}|{to_trend_id}|{effective_type}|{algorithm_version}".encode()
    ).hexdigest()
    return {
        "relationship_id": rel_id,
        "from_trend_id": from_trend_id,
        "to_trend_id": to_trend_id,
        "relationship_type": effective_type,
        "platform_scope": platform_scope,
        "market_scope": market_scope,
        "match_method": match_method,
        "confidence": confidence,
        "evidence_ids": list(dict.fromkeys(evidence_ids)),
        "algorithm_version": algorithm_version,
        "observed_at": observed_at_utc or datetime.now(UTC),
    }
