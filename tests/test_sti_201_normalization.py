import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from src.sti.contracts.control_plane import MarketConfidence
from src.sti.normalization.records import (
    normalize_display_name,
    normalize_market_confidence,
    normalize_observation_record,
    normalize_tag_key,
    parse_utc_timestamp,
)
from tests.test_sti_101_contracts import _make_valid_run


def _make_run_contract():
    return _make_valid_run(
        source_id="yugenox_ig_global",
        market_confidence=MarketConfidence.HIGH,
    )


class TestSti201Normalization(unittest.TestCase):
    def test_unicode_normalization_preserves_raw_and_display_name(self) -> None:
        nfd_vn = "Tie\u0302\u0301ng Vie\u0323\u0302t"
        self.assertEqual(normalize_display_name(nfd_vn), "Tiếng Việt")
        self.assertEqual(normalize_tag_key("#\uff47\uff4c\uff4f\uff42\uff41\uff4c\uff34\uff52\uff45\uff4e\uff44"), "globaltrend")

    def test_yugenox_display_name_null_fallback(self) -> None:
        contract = _make_run_contract()
        item = {
            "url": "https://www.instagram.com/explore/tags/globaltrend2/",
            "keyword": "globalTrend2",
            "displayName": None,
            "scrapedAt": "2026-12-16T05:30:00Z",
        }
        rec = normalize_observation_record(item, contract, snapshot_id="snap-1")
        self.assertIsNone(rec["raw_display_name"])
        self.assertEqual(rec["display_name"], "globalTrend2")
        self.assertEqual(rec["canonical_tag"], "globaltrend2")

    def test_timestamp_conversion_to_utc(self) -> None:
        dt_ict = parse_utc_timestamp("2026-12-16T13:00:00+07:00")
        dt_z = parse_utc_timestamp("2026-12-16T06:00:00Z")
        self.assertEqual(dt_ict, datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(dt_ict, dt_z)
        with self.assertRaises(ValueError):
            parse_utc_timestamp("2026-12-16T06:00:00")

    def test_market_confidence_bounds_and_precision(self) -> None:
        self.assertEqual(normalize_market_confidence(0.85), Decimal("0.8500"))
        self.assertEqual(normalize_market_confidence(MarketConfidence.HIGH), Decimal("0.8500"))
        with self.assertRaises(ValueError):
            normalize_market_confidence("-0.0001")
        with self.assertRaises(ValueError):
            normalize_market_confidence("1.0001")

    def test_provenance_preserved_across_transforms(self) -> None:
        contract = _make_run_contract()
        item = {"url": "https://www.instagram.com/explore/tags/ai/", "keyword": "ai"}
        rec = normalize_observation_record(
            item,
            contract,
            snapshot_id="snap-1",
            collected_at_utc=datetime(2026, 12, 16, 6, 5, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(rec["run_id"], str(contract.run_id))
        self.assertEqual(rec["source_id"], "yugenox_ig_global")
        self.assertEqual(rec["market_scope"], "GLOBAL")
        self.assertEqual(rec["market_confidence"], Decimal("0.8500"))
        self.assertEqual(rec["observed_at_utc"], contract.observation_window.end_utc)


if __name__ == "__main__":
    unittest.main()
