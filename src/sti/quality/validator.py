"""STI-203: Silver quality rules, deterministic quarantine builder, and batch evaluator."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from src.sti.contracts.control_plane import (
    CanonicalRunContract,
    CompletenessState,
    MarketScope,
    ResultState,
)

_CONFIDENCE_MIN = Decimal("0.0000")
_CONFIDENCE_MAX = Decimal("1.0000")
_DUPLICATE_RATE_QUANT = Decimal("0.0001")
_DEFAULT_DUPLICATE_THRESHOLD = Decimal("0.1000")

_REQUIRED_FIELDS = (
    "observation_id",
    "canonical_external_id",
    "run_id",
    "source_id",
    "market_scope",
    "market_confidence",
    "collected_at_utc",
)

_NON_NEGATIVE_METRIC_FIELDS = ("views", "likes", "comments", "shares", "saves", "reported_count")


@dataclass(frozen=True)
class BatchQualityResult:
    valid_records: list[dict[str, Any]]
    quarantined_records: list[dict[str, Any]]
    items_valid: int
    items_quarantined: int
    duplicate_count: int
    duplicate_rate: Decimal
    has_quality_warning: bool
    warning_reason: Optional[str]
    result_state: ResultState
    completeness_state: CompletenessState


def build_quarantine_id(
    run_id: str,
    target_table: str,
    record_key: str,
    raw_payload_json: str,
) -> str:
    """Build deterministic quarantine_id to prevent duplicate quarantine rows on retry."""
    payload_hash = hashlib.sha256(raw_payload_json.encode("utf-8")).hexdigest()[:16]
    raw = f"{run_id}|{target_table}|{record_key}|{payload_hash}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def validate_silver_observation(
    record: dict[str, Any],
    run_contract: CanonicalRunContract,
    max_future_skew_minutes: int = 15,
) -> tuple[list[str], list[str]]:
    """Validate a normalized Silver observation record and return all (rule_codes, error_messages)."""
    rule_codes: list[str] = []
    error_messages: list[str] = []

    for field in _REQUIRED_FIELDS:
        val = record.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            rule_codes.append("MISSING_REQUIRED_FIELD")
            error_messages.append(f"Missing required field: {field}")

    if record.get("run_id") and str(record["run_id"]) != str(run_contract.run_id):
        rule_codes.append("PROVENANCE_RUN_MISMATCH")
        error_messages.append("record.run_id does not match run_contract.run_id")

    if record.get("source_id") and str(record["source_id"]) != run_contract.source_id:
        rule_codes.append("PROVENANCE_SOURCE_MISMATCH")
        error_messages.append("record.source_id does not match run_contract.source_id")

    valid_scopes = {m.value for m in MarketScope}
    if record.get("market_scope") is not None and record.get("market_scope") not in valid_scopes:
        rule_codes.append("INVALID_MARKET_SCOPE")
        error_messages.append(f"Invalid market_scope: {record.get('market_scope')!r}")

    conf = record.get("market_confidence")
    if conf is not None:
        try:
            dec_conf = Decimal(str(conf))
            if dec_conf < _CONFIDENCE_MIN or dec_conf > _CONFIDENCE_MAX:
                rule_codes.append("INVALID_MARKET_CONFIDENCE")
                error_messages.append(f"market_confidence out of [0, 1]: {dec_conf}")
        except Exception:
            rule_codes.append("INVALID_MARKET_CONFIDENCE")
            error_messages.append(f"Invalid market_confidence: {conf!r}")

    collected = record.get("collected_at_utc")
    observed = record.get("observed_at_utc")
    for ts_name, ts_val in (("collected_at_utc", collected), ("observed_at_utc", observed)):
        if ts_val is not None:
            if not isinstance(ts_val, datetime) or ts_val.tzinfo is None or ts_val.utcoffset() is None:
                rule_codes.append("INVALID_TIMESTAMP_TZ")
                error_messages.append(f"{ts_name} must be timezone-aware UTC datetime")

    if (
        isinstance(collected, datetime)
        and isinstance(observed, datetime)
        and collected.tzinfo is not None
        and observed.tzinfo is not None
    ):
        if observed > collected + timedelta(minutes=max_future_skew_minutes):
            rule_codes.append("TIMESTAMP_FUTURE_SKEW")
            error_messages.append("observed_at_utc exceeds collected_at_utc + skew threshold")

    for metric in _NON_NEGATIVE_METRIC_FIELDS:
        m_val = record.get(metric)
        if m_val is not None and m_val < 0:
            rule_codes.append("NEGATIVE_METRIC")
            error_messages.append(f"Metric {metric} cannot be negative: {m_val}")

    return rule_codes, error_messages


def evaluate_batch_quality(
    records: list[dict[str, Any]],
    run_contract: CanonicalRunContract,
    target_table: str = "iceberg.sti_silver.trend_observations",
    duplicate_threshold: Decimal = _DEFAULT_DUPLICATE_THRESHOLD,
    quarantined_at: Optional[datetime] = None,
) -> BatchQualityResult:
    """Evaluate quality rules across a batch, separating valid vs quarantined records."""
    now_utc = quarantined_at or datetime.now(timezone.utc)
    valid_records: list[dict[str, Any]] = []
    quarantined_records: list[dict[str, Any]] = []
    seen_obs_ids: set[str] = set()
    duplicate_count = 0

    for idx, rec in enumerate(records):
        rule_codes, error_messages = validate_silver_observation(rec, run_contract)
        if rule_codes:
            raw_json = json.dumps(rec, default=str, sort_keys=True)
            rec_key = str(rec.get("canonical_external_id") or rec.get("observation_id") or idx)
            quarantined_records.append(
                {
                    "quarantine_id": build_quarantine_id(str(run_contract.run_id), target_table, rec_key, raw_json),
                    "run_id": str(run_contract.run_id),
                    "source_id": run_contract.source_id,
                    "target_table": target_table,
                    "rule_codes": json.dumps(rule_codes),
                    "error_messages": json.dumps(error_messages),
                    "raw_payload_json": raw_json,
                    "quarantined_at": now_utc,
                }
            )
            continue

        obs_id = str(rec["observation_id"])
        if obs_id in seen_obs_ids:
            duplicate_count += 1
        else:
            seen_obs_ids.add(obs_id)
            valid_records.append(rec)

    total = len(records)
    dup_rate = (
        (Decimal(duplicate_count) / Decimal(total)).quantize(_DUPLICATE_RATE_QUANT, rounding=ROUND_HALF_UP)
        if total > 0
        else Decimal("0.0000")
    )
    has_warning = dup_rate > duplicate_threshold
    warning_reason = "DUPLICATE_RATE_EXCEEDED" if has_warning else None

    items_valid = len(valid_records)
    items_quarantined = len(quarantined_records)

    # Never report clean EMPTY ("no trends") when truncated or quarantined records exist
    if run_contract.is_truncated or items_quarantined > 0:
        completeness = CompletenessState.PARTIAL
        result_state = ResultState.HAS_DATA if items_valid > 0 else ResultState.NOT_EVALUATED
    elif items_valid == 0:
        completeness = CompletenessState.COMPLETE
        result_state = ResultState.EMPTY
    else:
        completeness = CompletenessState.COMPLETE
        result_state = ResultState.HAS_DATA

    return BatchQualityResult(
        valid_records=valid_records,
        quarantined_records=quarantined_records,
        items_valid=items_valid,
        items_quarantined=items_quarantined,
        duplicate_count=duplicate_count,
        duplicate_rate=dup_rate,
        has_quality_warning=has_warning,
        warning_reason=warning_reason,
        result_state=result_state,
        completeness_state=completeness,
    )
