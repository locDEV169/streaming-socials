"""STI-305: Evidence-backed batch AI insights (returns insufficient_data when evidence is empty)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

DEFAULT_PROMPT_VERSION = "1.0.0"


def build_ai_insight(
    *,
    trend_id: str | None,
    platform: str,
    market_scope: str,
    insight_type: str,
    window_start: datetime,
    window_end: datetime,
    provider: str,
    model: str,
    evidence_ids: list[str],
    run_id: str,
    result_payload: dict[str, Any] | None = None,
    confidence: Decimal | None = None,
    prompt_version: str = DEFAULT_PROMPT_VERSION,
    generated_at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build an ai_insights record; returns insufficient_data if no evidence_ids exist."""
    ts = generated_at_utc or datetime.now(UTC)
    deduped_evidence = list(dict.fromkeys(evidence_ids))

    if not deduped_evidence:
        status = "insufficient_data"
        eff_confidence = None
        result_json = json.dumps({"reason": "NO_EVIDENCE_AVAILABLE"})
    else:
        status = "generated"
        eff_confidence = confidence
        result_json = json.dumps(result_payload or {})

    insight_id = hashlib.sha256(
        f"{trend_id or ''}|{platform}|{market_scope}|{insight_type}|"
        f"{window_start.astimezone(UTC).isoformat()}|{model}|{prompt_version}".encode()
    ).hexdigest()

    return {
        "insight_id": insight_id,
        "trend_id": trend_id,
        "platform": platform,
        "market_scope": market_scope,
        "insight_type": insight_type,
        "window_start": window_start.astimezone(UTC),
        "window_end": window_end.astimezone(UTC),
        "provider": provider,
        "model": model,
        "prompt_version": prompt_version,
        "evidence_ids": deduped_evidence,
        "confidence": eff_confidence,
        "status": status,
        "result_json": result_json,
        "generated_at": ts,
        "run_id": run_id,
    }
