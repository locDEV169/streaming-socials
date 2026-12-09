"""Contract tests for STI-101 canonical source/run contracts."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from src.sti.contracts import (
    CanonicalRunContract,
    CollectionMode,
    CompletenessState,
    ContractValidationError,
    ExecutionStatus,
    MarketConfidence,
    MarketScope,
    ObservationWindow,
    Platform,
    ResultState,
    SourceType,
)


def _make_valid_run(**overrides) -> CanonicalRunContract:
    now = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
    defaults = dict(
        run_id="run-001",
        logical_run_key="ig-global-2026-12-09",
        attempt_no=1,
        source_id="src-ig-global",
        source_config_id="cfg-ig-global-v1",
        platform=Platform.INSTAGRAM,
        source_type=SourceType.TREND_FEED,
        mode=CollectionMode.PRIMARY,
        market_scope=MarketScope.GLOBAL,
        observation_window=ObservationWindow(
            start_utc=now - timedelta(days=1),
            end_utc=now,
        ),
        scheduled_at_utc=now,
        schema_version="1.0.0",
        provider="apify",
        actor_version="yugenox/instagram-trends-scraper@1.2.0",
        config_fingerprint="sha256:abc123",
        execution_status=ExecutionStatus.SUCCESS,
        result_state=ResultState.HAS_DATA,
        completeness_state=CompletenessState.COMPLETE,
        market_confidence=MarketConfidence.HIGH,
        dataset_id="ds-001",
        items_fetched=100,
        items_persisted=100,
        cost_estimate=Decimal("0.25"),
        currency="USD",
        started_at_utc=now,
        finished_at_utc=now + timedelta(minutes=2),
    )
    defaults.update(overrides)
    return CanonicalRunContract(**defaults)


class TestCanonicalRunContract(unittest.TestCase):
    def test_valid_success_has_data(self) -> None:
        run = _make_valid_run()
        run.validate()

    def test_valid_success_empty(self) -> None:
        run = _make_valid_run(
            result_state=ResultState.EMPTY,
            items_fetched=0,
            items_persisted=0,
        )
        run.validate()

    def test_valid_partial_has_data(self) -> None:
        run = _make_valid_run(
            execution_status=ExecutionStatus.PARTIAL,
            result_state=ResultState.HAS_DATA,
            completeness_state=CompletenessState.PARTIAL,
            is_truncated=True,
            truncation_reason="PRIMARY_ITEM_LIMIT_REACHED",
        )
        run.validate()

    def test_valid_failed_not_evaluated(self) -> None:
        run = _make_valid_run(
            execution_status=ExecutionStatus.FAILED,
            result_state=ResultState.NOT_EVALUATED,
            completeness_state=CompletenessState.UNKNOWN,
            items_fetched=0,
            items_persisted=0,
        )
        run.validate()

    def test_valid_enrichment_with_parent(self) -> None:
        run = _make_valid_run(
            mode=CollectionMode.ENRICHMENT,
            parent_run_id="run-001",
        )
        run.validate()

    def test_rejects_missing_config_fingerprint(self) -> None:
        run = _make_valid_run(config_fingerprint="   ")
        with self.assertRaises(ContractValidationError):
            run.validate()

    def test_rejects_success_with_not_evaluated(self) -> None:
        run = _make_valid_run(
            execution_status=ExecutionStatus.SUCCESS,
            result_state=ResultState.NOT_EVALUATED,
        )
        with self.assertRaises(ContractValidationError):
            run.validate()

    def test_rejects_partial_without_partial_completeness(self) -> None:
        run = _make_valid_run(
            execution_status=ExecutionStatus.PARTIAL,
            result_state=ResultState.HAS_DATA,
            completeness_state=CompletenessState.COMPLETE,
        )
        with self.assertRaises(ContractValidationError):
            run.validate()

    def test_rejects_truncated_without_reason(self) -> None:
        run = _make_valid_run(is_truncated=True, truncation_reason=None)
        with self.assertRaises(ContractValidationError):
            run.validate()

    def test_rejects_cost_without_currency(self) -> None:
        run = _make_valid_run(cost_estimate=Decimal("1.00"), currency=None)
        with self.assertRaises(ContractValidationError):
            run.validate()

    def test_rejects_enrichment_without_parent_run_id(self) -> None:
        run = _make_valid_run(mode=CollectionMode.ENRICHMENT, parent_run_id=None)
        with self.assertRaises(ContractValidationError):
            run.validate()


if __name__ == "__main__":
    unittest.main()
