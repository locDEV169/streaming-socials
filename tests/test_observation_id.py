import unittest

from src.sti.adapters.instagram import build_observation_id, canonical_external_id


class TestObservationId(unittest.TestCase):
    def test_yugenox_ignores_section_and_rank_and_query_params(self) -> None:
        item_a = {
            "url": "https://www.instagram.com/explore/tags/ai/?utm_source=ig_web",
            "keyword": "ai",
            "kind": "hashtag",
            "section": "trending",
            "rank": 1,
        }
        item_b = {
            "url": "https://www.instagram.com/explore/tags/ai",
            "keyword": "ai",
            "kind": "hashtag",
            "section": "top",
            "rank": 5,
        }
        self.assertEqual(canonical_external_id(item_a), canonical_external_id(item_b))
        self.assertEqual(
            build_observation_id("snap-1", "yugenox_ig", item_a),
            build_observation_id("snap-1", "yugenox_ig", item_b),
        )

    def test_dami_prefers_post_id(self) -> None:
        item = {"postId": "123456", "postUrl": "https://www.instagram.com/p/abc/", "rank": 2}
        self.assertEqual(canonical_external_id(item), "123456")

    def test_apify_search_prefers_id(self) -> None:
        item = {"id": "999", "name": "vietnam", "rank": 3}
        self.assertEqual(canonical_external_id(item), "999")


if __name__ == "__main__":
    unittest.main()
