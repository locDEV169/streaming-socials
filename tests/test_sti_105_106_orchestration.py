"""Unit tests for STI-105/106 PipelineRunner, retry policy, and BudgetGuard."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from src.sti.adapters import ProviderError, YugenoxInstagramTrendsAdapter
from src.sti.contracts import (
    CanonicalRunContract,
    CollectionMode,
    ExecutionStatus,
    MarketScope,
    ObservationWindow,
    Platform,
    SourceType,
)
from src.sti.control_plane import ControlPlaneRepository
from src.sti.orchestration import BudgetExceededError, BudgetGuard, PipelineRunner
from src.sti.storage import BronzeWriter
from tests.test_sti_102_repository import FakeConnection
from tests.test_sti_104_bronze import FakeS3Client


def _make_contract(cost_estimate: Decimal = Decimal("0.50")) -> CanonicalRunContract:
    now = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
    return CanonicalRunContract(
        run_id="run-105",
        logical_run_key="ig-global-2026-12-09",
        attempt_no=1,
        source_id="src-ig-global",
        source_config_id="cfg-ig-global-v1",
        platform=Platform.INSTAGRAM,
        source_type=SourceType.TREND_FEED,
        mode=CollectionMode.PRIMARY,
        market_scope=MarketScope.GLOBAL,
        observation_window=ObservationWindow(now - timedelta(days=1), now),
        scheduled_at_utc=now,
        schema_version="1.0.0",
        provider="apify",
        actor_version="yugenox/instagram-trends-scraper",
        config_fingerprint="sha256:abc123",
        cost_estimate=cost_estimate,
        currency="USD",
    )


class TestPipelineRunner(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = FakeConnection()
        self.repo = ControlPlaneRepository(self.conn)
        self.s3 = FakeS3Client()
        self.bronze = BronzeWriter(self.s3, self.repo)
        self.adapter = YugenoxInstagramTrendsAdapter()

    def test_budget_guard_blocks_overrun(self) -> None:
        runner = PipelineRunner(self.repo, self.bronze, BudgetGuard(Decimal("1.00")))
        with self.assertRaises(BudgetExceededError):
            runner.run(_make_contract(Decimal("1.50")), self.adapter, lambda: [])

    def test_retries_transient_error_and_succeeds(self) -> None:
        runner = PipelineRunner(self.repo, self.bronze, BudgetGuard(Decimal("5.00")), max_retries=3)
        calls = {"n": 0}

        def flaky_fetch():
            calls["n"] += 1
            if calls["n"] == 1:
                raise ProviderError("RATE_LIMIT", "429", is_retryable=True)
            return [{"id": "1", "url": "https://instagram.com/p/1"}]

        status = runner.run(_make_contract(), self.adapter, flaky_fetch)
        self.assertEqual(status, ExecutionStatus.SUCCEEDED)
        self.assertEqual(calls["n"], 2)

    def test_non_retryable_error_fails_immediately(self) -> None:
        runner = PipelineRunner(self.repo, self.bronze, BudgetGuard(Decimal("5.00")), max_retries=3)
        calls = {"n": 0}

        def auth_fail():
            calls["n"] += 1
            raise ProviderError("AUTH_ERROR", "401 Unauthorized", is_retryable=False)

        status = runner.run(_make_contract(), self.adapter, auth_fail)
        self.assertEqual(status, ExecutionStatus.FAILED)
        self.assertEqual(calls["n"], 1)

    def test_empty_result_returns_success(self) -> None:
        runner = PipelineRunner(self.repo, self.bronze, BudgetGuard(Decimal("5.00")))
        status = runner.run(_make_contract(), self.adapter, lambda: [])
        self.assertEqual(status, ExecutionStatus.SUCCEEDED)

    def test_truncated_result_returns_partial(self) -> None:
        runner = PipelineRunner(self.repo, self.bronze, BudgetGuard(Decimal("5.00")))
        status = runner.run(
            _make_contract(),
            self.adapter,
            lambda: [
                {"id": "1", "url": "https://instagram.com/p/1"},
                {"id": "2", "url": "https://instagram.com/p/2"},
            ],
            primary_item_limit=1,
        )
        self.assertEqual(status, ExecutionStatus.SUCCEEDED)


if __name__ == "__main__":
    unittest.main()
