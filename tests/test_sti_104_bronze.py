"""Unit tests for STI-104 BronzeWriter and BronzeCleanupJob."""

from datetime import datetime, timedelta, timezone
import hashlib
import unittest

from src.sti.control_plane import ControlPlaneRepository
from src.sti.storage import BronzeCleanupJob, BronzeWriter
from tests.test_sti_102_repository import FakeConnection


class FakeS3Client:
    def __init__(self, fail_keys: set[str] | None = None) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.fail_keys = fail_keys or set()

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:
        self.objects[(Bucket, Key)] = Body

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        if Key in self.fail_keys:
            raise RuntimeError("S3 delete failed")
        self.objects.pop((Bucket, Key), None)


class TestBronzeStorage(unittest.TestCase):
    def test_write_jsonl_uploads_and_registers_manifest(self) -> None:
        s3 = FakeS3Client()
        conn = FakeConnection()
        repo = ControlPlaneRepository(conn)
        writer = BronzeWriter(s3, repo, bucket_name="sti-bronze", ttl_days=7)

        now = datetime(2026, 12, 9, 8, 0, 0, tzinfo=timezone.utc)
        result = writer.write_jsonl(
            platform="INSTAGRAM",
            market_scope="GLOBAL",
            run_date="2026-12-09",
            run_id="run-104",
            items=[{"id": "1"}, {"id": "2"}],
            now_utc=now,
        )

        self.assertEqual(result.object_key, "instagram/global/2026-12-09/run-104/part-000.jsonl")
        self.assertEqual(result.item_count, 2)
        self.assertEqual(result.expires_at, now + timedelta(days=7))

        stored = s3.objects[("sti-bronze", result.object_key)]
        self.assertEqual(hashlib.sha256(stored).hexdigest(), result.checksum_sha256)
        self.assertEqual(conn.committed, 1)

    def test_cleanup_job_is_idempotent_and_isolates_failures(self) -> None:
        s3 = FakeS3Client(fail_keys={"k2"})
        s3.objects[("sti-bronze", "k1")] = b"data1"
        s3.objects[("sti-bronze", "k2")] = b"data2"

        job = BronzeCleanupJob(s3)
        outcome = job.delete_expired([("sti-bronze", "k1"), ("sti-bronze", "k2")])

        self.assertEqual(outcome["deleted"], ["k1"])
        self.assertEqual(outcome["failed"], ["k2"])
        self.assertNotIn(("sti-bronze", "k1"), s3.objects)

    def test_run_cleanup_cycle_updates_manifest_state(self) -> None:
        s3 = FakeS3Client(fail_keys={"k2"})
        s3.objects[("sti-bronze", "k1")] = b"data1"
        s3.objects[("sti-bronze", "k2")] = b"data2"

        conn = FakeConnection()
        conn.cursor_obj.fetchall = lambda: [("k1",), ("k2",)]
        repo = ControlPlaneRepository(conn)

        job = BronzeCleanupJob(s3)
        outcome = job.run_cleanup_cycle(repo, now_utc=datetime(2026, 12, 11, tzinfo=timezone.utc))

        self.assertEqual(outcome["deleted"], ["k1"])
        self.assertEqual(outcome["failed"], ["k2"])
        self.assertEqual(conn.committed, 2)


if __name__ == "__main__":
    unittest.main()
