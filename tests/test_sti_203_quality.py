import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from src.sti.contracts.control_plane import CompletenessState, ResultState
from src.sti.quality.validator import build_quarantine_id, evaluate_batch_quality
from tests.test_sti_101_contracts import _make_valid_run


def _make_valid_record(run_contract, obs_id="obs-1", ext_id="ext-1"):
    now = datetime(2026, 12, 16, 6, 0, 0, tzinfo=timezone.utc)
    return {
        "observation_id": obs_id,
        "canonical_external_id": ext_id,
        "run_id": str(run_contract.run_id),
        "source_id": run_contract.source_id,
        "market_scope": run_contract.market_scope.value,
        "market_confidence": Decimal("0.8500"),
        "collected_at_utc": now,
        "observed_at_utc": now,
        "views": None,
        "likes": 10,
    }


class TestSti203Quality(unittest.TestCase):
    def test_collects_all_rule_codes_and_deterministic_quarantine_id(self) -> None:
        contract = _make_valid_run()
        bad_rec = {
            "observation_id": "",
            "canonical_external_id": "ext-bad",
            "run_id": "wrong-run",
            "source_id": contract.source_id,
            "market_scope": "INVALID",
            "market_confidence": Decimal("1.5000"),
            "collected_at_utc": datetime(2026, 12, 16, 6, 0, 0),  # naive
            "views": -5,
        }
        res = evaluate_batch_quality([bad_rec], contract)
        self.assertEqual(res.items_valid, 0)
        self.assertEqual(res.items_quarantined, 1)
        q = res.quarantined_records[0]
        rules = json.loads(q["rule_codes"])
        self.assertIn("MISSING_REQUIRED_FIELD", rules)
        self.assertIn("PROVENANCE_RUN_MISMATCH", rules)
        self.assertIn("INVALID_MARKET_SCOPE", rules)
        self.assertIn("INVALID_MARKET_CONFIDENCE", rules)
        self.assertIn("INVALID_TIMESTAMP_TZ", rules)
        self.assertIn("NEGATIVE_METRIC", rules)
        self.assertEqual(
            q["quarantine_id"],
            build_quarantine_id(str(contract.run_id), "iceberg.sti_silver.trend_observations", "ext-bad", q["raw_payload_json"]),
        )

    def test_duplicate_rate_warning_above_10_percent(self) -> None:
        contract = _make_valid_run()
        recs = [
            _make_valid_record(contract, obs_id="obs-1", ext_id="ext-1"),
            _make_valid_record(contract, obs_id="obs-1", ext_id="ext-1"),  # duplicate
            _make_valid_record(contract, obs_id="obs-2", ext_id="ext-2"),
        ]
        res = evaluate_batch_quality(recs, contract)
        self.assertEqual(res.duplicate_count, 1)
        self.assertEqual(res.duplicate_rate, Decimal("0.3333"))
        self.assertTrue(res.has_quality_warning)
        self.assertEqual(res.warning_reason, "DUPLICATE_RATE_EXCEEDED")

    def test_no_false_empty_when_truncated_or_quarantined(self) -> None:
        truncated_contract = _make_valid_run(is_truncated=True, truncation_reason="PRIMARY_ITEM_LIMIT_REACHED")
        res_trunc = evaluate_batch_quality([], truncated_contract)
        self.assertEqual(res_trunc.completeness_state, CompletenessState.PARTIAL)
        self.assertNotEqual(res_trunc.result_state, ResultState.EMPTY)

        clean_contract = _make_valid_run(is_truncated=False)
        res_empty = evaluate_batch_quality([], clean_contract)
        self.assertEqual(res_empty.completeness_state, CompletenessState.COMPLETE)
        self.assertEqual(res_empty.result_state, ResultState.EMPTY)


if __name__ == "__main__":
    unittest.main()
