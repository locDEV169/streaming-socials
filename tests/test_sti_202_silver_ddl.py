import pathlib
import unittest

DDL_PATH = pathlib.Path(__file__).resolve().parent.parent / "sql" / "iceberg" / "silver" / "V001__init_silver_tables.sql"


class TestSti202SilverDdl(unittest.TestCase):
    def setUp(self) -> None:
        self.sql = DDL_PATH.read_text(encoding="utf-8")

    def test_contains_all_four_silver_tables(self) -> None:
        for table in (
            "iceberg.sti_silver.trend_observations",
            "iceberg.sti_silver.content_items",
            "iceberg.sti_silver.content_item_sightings",
            "iceberg.sti_silver.content_metric_snapshots",
        ):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", self.sql)

    def test_market_scope_partitioning_and_confidence_type(self) -> None:
        self.assertIn("partitioning = ARRAY['market_scope', 'day(collected_at)']", self.sql)
        self.assertIn("market_confidence DECIMAL(5, 4) NOT NULL", self.sql)

    def test_metrics_are_nullable_and_not_defaulted_to_zero(self) -> None:
        for col in ("views BIGINT,", "likes BIGINT,", "comments BIGINT,", "shares BIGINT,", "saves BIGINT,"):
            self.assertIn(col, self.sql)
        self.assertNotIn("DEFAULT 0", self.sql)

    def test_retention_60_days_documented(self) -> None:
        self.assertIn("INTERVAL '60' DAY", self.sql)


if __name__ == "__main__":
    unittest.main()
