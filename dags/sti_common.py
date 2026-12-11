"""Shared configuration and contract builder for STI-105 Airflow DAGs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.sti.contracts import (
    CanonicalRunContract,
    CollectionMode,
    MarketScope,
    ObservationWindow,
    Platform,
    SourceType,
)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DAILY_SCHEDULE_CRON = "0 15 * * *"


def build_daily_contract(
    *,
    run_id: str,
    logical_date_utc: datetime,
    source_id: str,
    source_config_id: str,
    platform: Platform,
    source_type: SourceType,
    market_scope: MarketScope,
    provider: str,
    actor_version: str,
    config_fingerprint: str,
    cost_estimate: Decimal | None = None,
    currency: str | None = None,
) -> CanonicalRunContract:
    """Build and validate a daily PRIMARY CanonicalRunContract."""
    scheduled_utc = logical_date_utc.astimezone(timezone.utc)
    run_date_vn = scheduled_utc.astimezone(VN_TZ).strftime("%Y-%m-%d")
    logical_run_key = f"{platform.value.lower()}-{market_scope.value.lower()}-{run_date_vn}"

    contract = CanonicalRunContract(
        run_id=run_id,
        logical_run_key=logical_run_key,
        attempt_no=1,
        source_id=source_id,
        source_config_id=source_config_id,
        platform=platform,
        source_type=source_type,
        mode=CollectionMode.PRIMARY,
        market_scope=market_scope,
        observation_window=ObservationWindow(
            start_utc=scheduled_utc - timedelta(days=1),
            end_utc=scheduled_utc,
        ),
        scheduled_at_utc=scheduled_utc,
        schema_version="1.0.0",
        provider=provider,
        actor_version=actor_version,
        config_fingerprint=config_fingerprint,
        cost_estimate=cost_estimate,
        currency=currency,
    )
    contract.validate()
    return contract
