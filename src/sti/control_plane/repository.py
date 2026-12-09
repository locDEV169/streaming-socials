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
        sql = """
            INSERT INTO sti_control.collection_runs (
                run_id, logical_run_key, attempt_no, source_config_id,
                parent_run_id, mode, market_scope, window_start, window_end,
                scheduled_at, execution_status, result_state, completeness_state,
                market_confidence, schema_version, provider, actor_version,
                dataset_id, items_fetched, items_persisted, is_truncated,
                truncation_reason, cost_estimate, cost_actual, currency,
                started_at, finished_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s
            )
        """
        params = (
            contract.run_id,
            contract.logical_run_key,
            contract.attempt_no,
            contract.source_config_id,
            contract.parent_run_id,
            contract.mode.value,
            contract.market_scope.value,
            contract.observation_window.start_utc,
            contract.observation_window.end_utc,
            contract.scheduled_at_utc,
            contract.execution_status.value,
            contract.result_state.value,
            contract.completeness_state.value,
            contract.market_confidence.value,
            contract.schema_version,
            contract.provider,
            contract.actor_version,
            contract.dataset_id,
            contract.items_fetched,
            contract.items_persisted,
            contract.is_truncated,
            contract.truncation_reason,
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
                items_persisted = %s,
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
    ) -> None:
        """Register a Bronze S3 object in sti_control.object_manifests."""
        sql = """
            INSERT INTO sti_control.object_manifests (
                object_key, run_id, bucket_name, format,
                checksum_sha256, byte_size, item_count, expires_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cur = self._conn.cursor()
        cur.execute(
            sql,
            (
                object_key,
                run_id,
                bucket_name,
                object_format,
                checksum_sha256,
                byte_size,
                item_count,
                expires_at,
            ),
        )
        self._conn.commit()
