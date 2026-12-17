"""STI-304: Global -> Vietnam opportunity candidates distinguishing not-observed from source failure."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

DEFAULT_TRANSFORM_VERSION = "1.0.0"


def build_opportunity_candidate(
    *,
    global_trend_id: str,
    target_market: str,
    window_start: datetime,
    window_end: datetime,
    vn_trend_id: str | None,
    vn_source_healthy: bool,
    evidence_ids: list[str],
    score_components: dict[str, Any] | None = None,
    transform_version: str = DEFAULT_TRANSFORM_VERSION,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build an opportunity_candidates record without mistaking source failure for novelty."""
    if not vn_source_healthy:
        status = "INSUFFICIENT_VN_COVERAGE"
    elif vn_trend_id is not None:
        status = "ALREADY_ACTIVE_IN_VN"
    else:
        status = "EMERGING_OPPORTUNITY"

    cid = hashlib.sha256(
        f"{global_trend_id}|{target_market}|{window_start.astimezone(UTC).isoformat()}|"
        f"{window_end.astimezone(UTC).isoformat()}|{transform_version}".encode()
    ).hexdigest()

    return {
        "candidate_id": cid,
        "global_trend_id": global_trend_id,
        "vn_trend_id": vn_trend_id,
        "target_market": target_market,
        "window_start": window_start.astimezone(UTC),
        "window_end": window_end.astimezone(UTC),
        "candidate_status": status,
        "score_components": json.dumps(score_components or {}),
        "evidence_ids": list(dict.fromkeys(evidence_ids)),
        "transform_version": transform_version,
        "created_at": now_utc or datetime.now(UTC),
    }
