"""Append-only Bronze JSONL writer and idempotent 7-day S3 cleanup."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any, Protocol

from src.sti.control_plane import ControlPlaneRepository


class S3ClientProtocol(Protocol):
    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> Any: ...
    def delete_object(self, *, Bucket: str, Key: str) -> Any: ...


@dataclass(frozen=True)
class BronzeWriteResult:
    object_key: str
    checksum_sha256: str
    byte_size: int
    item_count: int
    expires_at: datetime


class BronzeWriter:
    """Writes normalized/raw items as append-only JSONL to Bronze S3 and registers manifest."""

    def __init__(
        self,
        s3_client: S3ClientProtocol,
        repo: ControlPlaneRepository,
        bucket_name: str = "sti-bronze",
        ttl_days: int = 7,
    ) -> None:
        self._s3 = s3_client
        self._repo = repo
        self._bucket = bucket_name
        self._ttl_days = ttl_days

    def write_jsonl(
        self,
        *,
        platform: str,
        market_scope: str,
        run_date: str,
        run_id: str,
        items: list[dict[str, Any]],
        now_utc: datetime | None = None,
    ) -> BronzeWriteResult:
        now = now_utc or datetime.now(timezone.utc)
        object_key = f"{platform.lower()}/{market_scope.lower()}/{run_date}/{run_id}/part-000.jsonl"
        payload = "\n".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True) for item in items
        ).encode("utf-8")
        checksum = hashlib.sha256(payload).hexdigest()
        expires_at = now + timedelta(days=self._ttl_days)

        self._s3.put_object(Bucket=self._bucket, Key=object_key, Body=payload)
        self._repo.register_object_manifest(
            object_key=object_key,
            run_id=run_id,
            bucket_name=self._bucket,
            object_format="JSONL",
            checksum_sha256=checksum,
            byte_size=len(payload),
            item_count=len(items),
            expires_at=expires_at,
        )
        return BronzeWriteResult(
            object_key=object_key,
            checksum_sha256=checksum,
            byte_size=len(payload),
            item_count=len(items),
            expires_at=expires_at,
        )


class BronzeCleanupJob:
    """Idempotent cleanup job for expired Bronze S3 objects."""

    def __init__(self, s3_client: S3ClientProtocol, bucket_name: str = "sti-bronze") -> None:
        self._s3 = s3_client
        self._bucket = bucket_name

    def delete_expired(
        self, expired_objects: list[tuple[str, str]]
    ) -> dict[str, list[str]]:
        deleted: list[str] = []
        failed: list[str] = []
        for bucket, key in expired_objects:
            try:
                self._s3.delete_object(Bucket=bucket, Key=key)
                deleted.append(key)
            except Exception:
                failed.append(key)
        return {"deleted": deleted, "failed": failed}

    def run_cleanup_cycle(
        self,
        repo: ControlPlaneRepository,
        now_utc: datetime | None = None,
        limit: int = 100,
    ) -> dict[str, list[str]]:
        """Fetch expired manifests from PostgreSQL, delete from S3, and update manifest state."""
        now = now_utc or datetime.now(timezone.utc)
        expired = repo.list_expired_manifests(now, limit=limit)
        deleted: list[str] = []
        failed: list[str] = []
        for key in expired:
            try:
                self._s3.delete_object(Bucket=self._bucket, Key=key)
                repo.mark_manifest_deleted(key, now)
                deleted.append(key)
            except Exception as exc:
                repo.mark_manifest_delete_failed(key, str(exc))
                failed.append(key)
        return {"deleted": deleted, "failed": failed}
