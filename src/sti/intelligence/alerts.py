"""STI-306: Evidence-backed trend and data-health alerts with deduplication."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any


def build_alert_dedup_key(alert_type: str, subject_id: str, window_bucket: str) -> str:
    """Build deterministic dedup_key to prevent duplicate alert delivery."""
    return hashlib.sha256(f"{alert_type}|{subject_id}|{window_bucket}".encode()).hexdigest()


def create_alert(
    *,
    alert_type: str,
    subject_id: str,
    window_bucket: str,
    severity: str,
    message: str,
    evidence_ids: list[str],
    created_at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Create an evidence-backed alert record."""
    if not evidence_ids:
        raise ValueError("Alerts must include at least one evidence_id or run_id.")
    dedup_key = build_alert_dedup_key(alert_type, subject_id, window_bucket)
    return {
        "alert_id": dedup_key,
        "dedup_key": dedup_key,
        "alert_type": alert_type,
        "subject_id": subject_id,
        "window_bucket": window_bucket,
        "severity": severity,
        "message": message,
        "evidence_ids": list(dict.fromkeys(evidence_ids)),
        "created_at": created_at_utc or datetime.now(UTC),
    }


def filter_unsent_alerts(
    alerts: list[dict[str, Any]],
    sent_dedup_keys: set[str],
) -> list[dict[str, Any]]:
    """Filter out alerts whose dedup_key has already been sent."""
    to_send: list[dict[str, Any]] = []
    seen = set(sent_dedup_keys)
    for alert in alerts:
        key = alert["dedup_key"]
        if key not in seen:
            seen.add(key)
            to_send.append(alert)
    return to_send
