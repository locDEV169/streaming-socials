"""Unit tests for STI-102 ControlPlaneRepository."""

from datetime import datetime, timedelta, timezone
import unittest

from src.sti.contracts import (
    CanonicalRunContract,
    CollectionMode,
    CompletenessState,
    ContractValidationError,
    ExecutionStatus,
    MarketScope,
    ObservationWindow,
    Platform,
    ResultState,
    SourceType,
)
from src.sti.control_plane import ControlPlaneRepository


class FakeCursor:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple]] = []

    def execute(self, query: str, params: tuple = ()) -> None:
        self.executed.append((query, params))

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self) -> None:
        self.cursor_obj = FakeCursor()
        self.committed = 0

    def cursor(self) -> FakeCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.committed += 1


class TestControlPlaneRepository(unittest.TestCase):
    def test_create_collection_run_validates_and_commits(self) -> None:
        conn = FakeConnection()
        repo = ControlPlaneRepository(conn)
        now = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
        contract = CanonicalRunContract(
            run_id="run-102",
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
            actor_version="yugenox/instagram-trends-scraper@1.2.0",
            config_fingerprint="sha256:abc123",
        )
        repo.create_collection_run(contract)
        self.assertEqual(conn.committed, 1)
        self.assertEqual(len(conn.cursor_obj.executed), 1)
        sql, params = conn.cursor_obj.executed[0]
        self.assertIn("INSERT INTO sti_control.collection_runs", sql)
        self.assertEqual(params[0], "run-102")

    def test_create_collection_run_rejects_invalid_contract_before_db(self) -> None:
        conn = FakeConnection()
        repo = ControlPlaneRepository(conn)
        now = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
        bad_contract = CanonicalRunContract(
            run_id="run-bad",
            logical_run_key="ig-global-2026-12-09",
            attempt_no=1,
            source_id="src-ig-global",
            source_config_id="cfg-ig-global-v1",
            platform=Platform.INSTAGRAM,
            source_type=SourceType.TREND_FEED,
            mode=CollectionMode.ENRICHMENT,
            parent_run_id=None,  # invalid for ENRICHMENT
            market_scope=MarketScope.GLOBAL,
            observation_window=ObservationWindow(now - timedelta(days=1), now),
            scheduled_at_utc=now,
            schema_version="1.0.0",
            provider="apify",
            actor_version="yugenox/instagram-trends-scraper@1.2.0",
            config_fingerprint="sha256:abc123",
        )
        with self.assertRaises(ContractValidationError):
            repo.create_collection_run(bad_contract)
        self.assertEqual(conn.committed, 0)

    def test_transition_run_state_and_manifest_registration(self) -> None:
        conn = FakeConnection()
        repo = ControlPlaneRepository(conn)
        now = datetime(2026, 12, 9, 8, 5, 0, tzinfo=timezone.utc)

        repo.transition_run_state(
            run_id="run-102",
            execution_status=ExecutionStatus.SUCCEEDED,
            result_state=ResultState.HAS_DATA,
            completeness_state=CompletenessState.COMPLETE,
            items_fetched=50,
            items_persisted=50,
            finished_at=now,
        )
        repo.record_collection_error(
            error_id="err-1",
            run_id="run-102",
            stage="FETCH",
            stage_attempt_no=1,
            error_code="RATE_LIMIT",
            message_redacted="429 Too Many Requests",
            is_retryable=True,
        )
        repo.register_object_manifest(
            object_key="instagram/global/2026-12-09/run-102/part-000.jsonl",
            run_id="run-102",
            bucket_name="sti-bronze",
            object_format="JSONL",
            checksum_sha256="a" * 64,
            byte_size=2048,
            item_count=50,
            expires_at=now + timedelta(days=7),
        )
        self.assertEqual(conn.committed, 3)
        self.assertEqual(len(conn.cursor_obj.executed), 3)


if __name__ == "__main__":
    unittest.main()
