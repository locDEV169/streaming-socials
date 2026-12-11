"""Unit tests for STI-105 shared DAG contract builder."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest

from dags.sti_common import DAILY_SCHEDULE_CRON, VN_TZ, build_daily_contract
from src.sti.contracts import MarketScope, Platform, SourceType


class TestStiCommonDagHelper(unittest.TestCase):
    def test_schedule_is_15_00_vn(self) -> None:
        self.assertEqual(DAILY_SCHEDULE_CRON, "0 15 * * *")
        self.assertEqual(str(VN_TZ), "Asia/Ho_Chi_Minh")

    def test_build_daily_contract_sets_logical_run_key_in_vn_date(self) -> None:
        # 2026-12-09 08:00 UTC == 2026-12-09 15:00 Asia/Ho_Chi_Minh
        logical_utc = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
        contract = build_daily_contract(
            run_id="run-dag-1",
            logical_date_utc=logical_utc,
            source_id="src-ig-global",
            source_config_id="cfg-ig-global-v1",
            platform=Platform.INSTAGRAM,
            source_type=SourceType.TREND_FEED,
            market_scope=MarketScope.GLOBAL,
            provider="apify",
            actor_version="yugenox/instagram-trends-scraper",
            config_fingerprint="sha256:abc",
            cost_estimate=Decimal("0.50"),
            currency="USD",
        )
        self.assertEqual(contract.logical_run_key, "instagram-global-2026-12-09")
        self.assertEqual(contract.scheduled_at_utc, logical_utc)


if __name__ == "__main__":
    unittest.main()
