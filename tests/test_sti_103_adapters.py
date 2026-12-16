"""Offline fixture tests for STI-103 Instagram provider adapters."""

import json
from pathlib import Path
import unittest

from src.sti.adapters import (
    ApifyActorFetcher,
    ApifyInstagramSearchAdapter,
    DamiInstagramTrendsAdapter,
    ProviderError,
    YugenoxInstagramTrendsAdapter,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class TestInstagramAdapters(unittest.TestCase):
    def test_yugenox_valid_and_nullable_fields(self) -> None:
        adapter = YugenoxInstagramTrendsAdapter()
        result = adapter.parse_items(
            [
                {"id": "101", "url": "https://instagram.com/p/101", "likesCount": 42},
                {"id": "102", "url": "https://instagram.com/p/102", "caption": None},
            ],
            dataset_id="ds-yug-1",
        )
        self.assertFalse(result.is_truncated)
        self.assertEqual(len(result.items), 2)
        self.assertEqual(result.items[0]["external_id"], "101")
        self.assertIsNone(result.items[1]["caption"])

    def test_yugenox_truncation_at_primary_item_limit(self) -> None:
        adapter = YugenoxInstagramTrendsAdapter()
        raw = [{"id": str(i), "url": f"https://instagram.com/p/{i}"} for i in range(3)]
        result = adapter.parse_items(raw, primary_item_limit=2)
        self.assertTrue(result.is_truncated)
        self.assertEqual(result.truncation_reason, "PRIMARY_ITEM_LIMIT_REACHED")
        self.assertEqual(len(result.items), 2)

    def test_apify_search_valid(self) -> None:
        adapter = ApifyInstagramSearchAdapter()
        result = adapter.parse_items([{"id": "h1", "name": "pho", "postsCount": 1200}])
        self.assertEqual(result.items[0]["name"], "pho")

    def test_dami_valid(self) -> None:
        adapter = DamiInstagramTrendsAdapter()
        result = adapter.parse_items([{"postId": "d1", "postUrl": "https://instagram.com/p/d1"}])
        self.assertEqual(result.items[0]["external_id"], "d1")

    def test_schema_drift_raises_non_retryable_provider_error(self) -> None:
        adapter = YugenoxInstagramTrendsAdapter()
        with self.assertRaises(ProviderError) as ctx:
            adapter.parse_items([{"id": "101"}])  # missing required 'url'
        self.assertEqual(ctx.exception.error_code, "SCHEMA_DRIFT")
        self.assertFalse(ctx.exception.is_retryable)

    def test_offline_json_fixtures_parse_cleanly(self) -> None:
        yug_raw = json.loads((FIXTURES_DIR / "yugenox_global.json").read_text(encoding="utf-8"))
        vn_raw = json.loads((FIXTURES_DIR / "apify_vn_discovery.json").read_text(encoding="utf-8"))
        dami_raw = json.loads((FIXTURES_DIR / "dami_comparison.json").read_text(encoding="utf-8"))

        self.assertEqual(len(YugenoxInstagramTrendsAdapter().parse_items(yug_raw).items), 2)
        self.assertEqual(len(ApifyInstagramSearchAdapter().parse_items(vn_raw).items), 2)
        self.assertEqual(len(DamiInstagramTrendsAdapter().parse_items(dami_raw).items), 1)

    def test_apify_fetcher_rejects_empty_token(self) -> None:
        with self.assertRaises(ValueError):
            ApifyActorFetcher("   ")


if __name__ == "__main__":
    unittest.main()
