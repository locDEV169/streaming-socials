"""Provider-neutral canonical run contract aligned with sti_control schema."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional


class ContractValidationError(ValueError):
    """Raised when a canonical contract violates control-plane invariants."""


class Platform(str, Enum):
    INSTAGRAM = "INSTAGRAM"
    TIKTOK = "TIKTOK"


class SourceType(str, Enum):
    TREND_FEED = "TREND_FEED"
    SEARCH_DISCOVERY = "SEARCH_DISCOVERY"
    HASHTAG_CHALLENGE = "HASHTAG_CHALLENGE"
    CREATOR_PROFILE = "CREATOR_PROFILE"


class CollectionMode(str, Enum):
    PRIMARY = "PRIMARY"
    ENRICHMENT = "ENRICHMENT"


class MarketScope(str, Enum):
    GLOBAL = "GLOBAL"
    VIETNAM = "VIETNAM"


class ExecutionStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ResultState(str, Enum):
    NOT_EVALUATED = "NOT_EVALUATED"
    HAS_DATA = "HAS_DATA"
    EMPTY = "EMPTY"


class CompletenessState(str, Enum):
    UNKNOWN = "UNKNOWN"
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"


class MarketConfidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ObservationWindow:
    """UTC observation window for a collection run."""

    start_utc: datetime
    end_utc: datetime

    def validate(self) -> None:
        if self.start_utc.tzinfo is None or self.end_utc.tzinfo is None:
            raise ContractValidationError("ObservationWindow timestamps must be timezone-aware (UTC).")
        if self.end_utc <= self.start_utc:
            raise ContractValidationError("ObservationWindow end_utc must be after start_utc.")


@dataclass(frozen=True)
class CanonicalRunContract:
    """Provider-neutral canonical contract for a single collection run attempt."""

    run_id: str
    logical_run_key: str
    attempt_no: int
    source_id: str
    source_config_id: str
    platform: Platform
    source_type: SourceType
    mode: CollectionMode
    market_scope: MarketScope
    observation_window: ObservationWindow
    scheduled_at_utc: datetime
    schema_version: str
    provider: str
    actor_version: str
    config_fingerprint: str
    execution_status: ExecutionStatus = ExecutionStatus.QUEUED
    result_state: ResultState = ResultState.NOT_EVALUATED
    completeness_state: CompletenessState = CompletenessState.UNKNOWN
    market_confidence: MarketConfidence = MarketConfidence.UNKNOWN
    parent_run_id: Optional[str] = None
    dataset_id: Optional[str] = None
    items_fetched: int = 0
    items_persisted: int = 0
    is_truncated: bool = False
    truncation_reason: Optional[str] = None
    cost_estimate: Optional[Decimal] = None
    cost_actual: Optional[Decimal] = None
    currency: Optional[str] = None
    started_at_utc: Optional[datetime] = None
    finished_at_utc: Optional[datetime] = None
    metadata: dict[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        """Validate all control-plane invariants for this run contract."""
        self._validate_required_strings()
        self._validate_attempt_and_parent()
        self.observation_window.validate()
        self._validate_timestamps()
        self._validate_state_shape()
        self._validate_counts_and_truncation()
        self._validate_cost()

    def _validate_required_strings(self) -> None:
        required = {
            "run_id": self.run_id,
            "logical_run_key": self.logical_run_key,
            "source_id": self.source_id,
            "source_config_id": self.source_config_id,
            "schema_version": self.schema_version,
            "provider": self.provider,
            "actor_version": self.actor_version,
            "config_fingerprint": self.config_fingerprint,
        }
        for name, value in required.items():
            if not isinstance(value, str) or not value.strip():
                raise ContractValidationError(f"{name} must be a non-empty string.")

    def _validate_attempt_and_parent(self) -> None:
        if self.attempt_no < 1:
            raise ContractValidationError("attempt_no must be >= 1.")
        if self.mode == CollectionMode.ENRICHMENT and not self.parent_run_id:
            raise ContractValidationError("ENRICHMENT runs require parent_run_id.")
        if self.mode == CollectionMode.PRIMARY and self.parent_run_id is not None:
            raise ContractValidationError("PRIMARY runs must not set parent_run_id.")

    def _validate_timestamps(self) -> None:
        if self.scheduled_at_utc.tzinfo is None:
            raise ContractValidationError("scheduled_at_utc must be timezone-aware (UTC).")
        if self.started_at_utc is not None and self.started_at_utc.tzinfo is None:
            raise ContractValidationError("started_at_utc must be timezone-aware (UTC).")
        if self.finished_at_utc is not None and self.finished_at_utc.tzinfo is None:
            raise ContractValidationError("finished_at_utc must be timezone-aware (UTC).")
        if self.started_at_utc and self.finished_at_utc and self.finished_at_utc < self.started_at_utc:
            raise ContractValidationError("finished_at_utc cannot be earlier than started_at_utc.")

    def _validate_state_shape(self) -> None:
        non_evaluated_statuses = {
            ExecutionStatus.QUEUED,
            ExecutionStatus.RUNNING,
            ExecutionStatus.FAILED,
            ExecutionStatus.CANCELLED,
        }
        if self.execution_status in non_evaluated_statuses:
            if self.result_state != ResultState.NOT_EVALUATED:
                raise ContractValidationError(
                    f"{self.execution_status.value} runs must have result_state=NOT_EVALUATED."
                )
            return

        if self.execution_status == ExecutionStatus.SUCCESS:
            if self.result_state not in {ResultState.HAS_DATA, ResultState.EMPTY}:
                raise ContractValidationError("SUCCESS runs must have result_state=HAS_DATA or EMPTY.")
            return

        if self.execution_status == ExecutionStatus.PARTIAL:
            if self.result_state != ResultState.HAS_DATA:
                raise ContractValidationError("PARTIAL runs must have result_state=HAS_DATA.")
            if self.completeness_state != CompletenessState.PARTIAL:
                raise ContractValidationError("PARTIAL runs must have completeness_state=PARTIAL.")

    def _validate_counts_and_truncation(self) -> None:
        if self.items_fetched < 0 or self.items_persisted < 0:
            raise ContractValidationError("items_fetched and items_persisted must be >= 0.")
        if self.items_persisted > self.items_fetched:
            raise ContractValidationError("items_persisted cannot exceed items_fetched.")
        if self.is_truncated and (not self.truncation_reason or not self.truncation_reason.strip()):
            raise ContractValidationError("truncation_reason is required when is_truncated=True.")
        if not self.is_truncated and self.truncation_reason is not None:
            raise ContractValidationError("truncation_reason must be None when is_truncated=False.")

    def _validate_cost(self) -> None:
        if self.cost_estimate is not None and self.cost_estimate < 0:
            raise ContractValidationError("cost_estimate must be >= 0.")
        if self.cost_actual is not None and self.cost_actual < 0:
            raise ContractValidationError("cost_actual must be >= 0.")
        if (self.cost_estimate is not None or self.cost_actual is not None) and (
            not self.currency or not self.currency.strip()
        ):
            raise ContractValidationError("currency is required when cost_estimate or cost_actual is set.")
