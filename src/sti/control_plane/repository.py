"""Repository layer for interacting with the sti_control PostgreSQL schema."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional, Protocol

from src.sti.contracts import (
    CanonicalRunContract,
    CompletenessState,
    ExecutionStatus,
    ResultState,
)


class CursorProtocol(Protocol):
    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Any: ...
    def fetchone(self) -> Optional[tuple[Any, ...]]: ...
    def fetchall(self) -> list[tuple[Any, ...]]: ...


class ConnectionProtocol(Protocol):
    def cursor(self) -> CursorProtocol: ...
    def commit(self) -> None: ...


class ControlPlaneRepository:
    """Thin repository over sti_control tables using DB-API 2.0 connections."""

    def __init__(self, conn: ConnectionProtocol) -> None:
        self._conn = conn

    def create_collection_run(self, contract: CanonicalRunContract) -> None:
        """Validate and insert a new collection_runs row."""
        contract.validate()
        run_kind = "COLLECTION" if contract.mode.value == "PRIMARY" else "ENRICHMENT"
        sql = """
            INSERT INTO sti_control.collection_runs (
                run_id, logical_run_key, attempt_no, source_config_id,
                parent_run_id, run_kind, window_start, window_end,
                scheduled_at, execution_status, result_state, completeness_state,
                schema_version, dataset_id, config_fingerprint,
                items_fetched, items_written, is_truncated,
                cost_estimate, cost_actual, currency,
                started_at, finished_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s
            )
        """
        params = (
            contract.run_id,
            contract.logical_run_key,
            contract.attempt_no,
            contract.source_config_id,
            contract.parent_run_id,
            run_kind,
            contract.observation_window.start_utc,
            contract.observation_window.end_utc,
            contract.scheduled_at_utc,
            contract.execution_status.value,
            contract.result_state.value,
            contract.completeness_state.value,
            contract.schema_version,
            contract.dataset_id,
            contract.config_fingerprint,
            contract.items_fetched,
            contract.items_persisted,
            contract.is_truncated,
            contract.cost_estimate,
            contract.cost_actual,
            contract.currency,
            contract.started_at_utc,
            contract.finished_at_utc,
        )
        cur = self._conn.cursor()
        cur.execute(sql, params)
        self._conn.commit()

    def transition_run_state(
        self,
        run_id: str,
        execution_status: ExecutionStatus,
        result_state: ResultState,
        completeness_state: CompletenessState,
        items_fetched: int = 0,
        items_persisted: int = 0,
        finished_at: Optional[datetime] = None,
    ) -> None:
        """Update run state; PostgreSQL trigger guard_run_state_transition enforces validity."""
        sql = """
            UPDATE sti_control.collection_runs
            SET execution_status = %s,
                result_state = %s,
                completeness_state = %s,
                items_fetched = %s,
                items_written = %s,
                finished_at = COALESCE(%s, finished_at)
            WHERE run_id = %s
        """
        cur = self._conn.cursor()
        cur.execute(
            sql,
            (
                execution_status.value,
                result_state.value,
                completeness_state.value,
                items_fetched,
                items_persisted,
                finished_at,
                run_id,
            ),
        )
        self._conn.commit()

    def record_collection_error(
        self,
        error_id: str,
        run_id: str,
        stage: str,
        stage_attempt_no: int,
        error_code: str,
        message_redacted: str,
        is_retryable: bool,
    ) -> None:
        """Insert a redacted stage-level error into sti_control.collection_errors."""
        sql = """
            INSERT INTO sti_control.collection_errors (
                error_id, run_id, stage, stage_attempt_no,
                error_code, message_redacted, is_retryable
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        cur = self._conn.cursor()
        cur.execute(
            sql,
            (
                error_id,
                run_id,
                stage,
                stage_attempt_no,
                error_code,
                message_redacted,
                is_retryable,
            ),
        )
        self._conn.commit()

    def register_object_manifest(
        self,
        object_key: str,
        run_id: str,
        bucket_name: str,
        object_format: str,
        checksum_sha256: str,
        byte_size: int,
        item_count: int,
        expires_at: datetime,
        schema_version: str = "1.0.0",
    ) -> None:
        """Register a Bronze S3 object in sti_control.object_manifests."""
        _ = bucket_name  # bucket is configured at storage layer
        sql = """
            INSERT INTO sti_control.object_manifests (
                object_key, run_id, format, schema_version,
                checksum_sha256, byte_size, item_count, expires_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cur = self._conn.cursor()
        cur.execute(
            sql,
            (
                object_key,
                run_id,
                object_format,
                schema_version,
                checksum_sha256,
                byte_size,
                item_count,
                expires_at,
            ),
        )
        self._conn.commit()

    def list_expired_manifests(
        self, now_utc: datetime, limit: int = 100
    ) -> list[str]:
        """Return object_keys ready for 7-day cleanup."""
        sql = """
            SELECT object_key
            FROM sti_control.object_manifests
            WHERE expires_at < %s
              AND deleted_at IS NULL
            ORDER BY expires_at ASC
            LIMIT %s
        """
        cur = self._conn.cursor()
        cur.execute(sql, (now_utc, limit))
        return [row[0] for row in cur.fetchall()]

    def mark_manifest_deleted(self, object_key: str, deleted_at: datetime) -> None:
        """Mark a Bronze manifest as deleted and increment cleanup_attempt_count."""
        sql = """
            UPDATE sti_control.object_manifests
            SET deleted_at = %s,
                delete_error = NULL,
                cleanup_attempt_count = cleanup_attempt_count + 1
            WHERE object_key = %s
        """
        cur = self._conn.cursor()
        cur.execute(sql, (deleted_at, object_key))
        self._conn.commit()

    def mark_manifest_delete_failed(self, object_key: str, error_message: str) -> None:
        """Record a failed cleanup attempt without setting deleted_at."""
        sql = """
            UPDATE sti_control.object_manifests
            SET delete_error = %s,
                cleanup_attempt_count = cleanup_attempt_count + 1
            WHERE object_key = %s
        """
        cur = self._conn.cursor()
        cur.execute(sql, (error_message[:500], object_key))
        self._conn.commit()
