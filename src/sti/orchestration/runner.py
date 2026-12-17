"""Orchestration runner with retry policy, budget guard, and state transitions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from src.sti.adapters import BaseProviderAdapter, ProviderError
from src.sti.contracts import (
    CanonicalRunContract,
    CompletenessState,
    ExecutionStatus,
    ResultState,
)
from src.sti.control_plane import ControlPlaneRepository
from src.sti.storage import BronzeWriter


class BudgetExceededError(RuntimeError):
    """Raised when estimated or actual spend exceeds configured cap."""


class BudgetGuard:
    """Enforces spend caps before executing a collection run."""

    def __init__(self, spend_cap: Decimal) -> None:
        self._spend_cap = spend_cap

    def check(self, cost_estimate: Decimal | None) -> None:
        if cost_estimate is not None and cost_estimate > self._spend_cap:
            raise BudgetExceededError(
                f"Estimated cost {cost_estimate} exceeds spend cap {self._spend_cap}."
            )


class PipelineRunner:
    """Executes a single collection run with retry, budget guard, and Bronze persistence."""

    def __init__(
        self,
        repo: ControlPlaneRepository,
        bronze_writer: BronzeWriter,
        budget_guard: BudgetGuard,
        max_retries: int = 3,
    ) -> None:
        self._repo = repo
        self._bronze = bronze_writer
        self._budget = budget_guard
        self._max_retries = max_retries

    def run(
        self,
        contract: CanonicalRunContract,
        adapter: BaseProviderAdapter,
        fetcher: Callable[[], list[dict[str, Any]]],
        *,
        primary_item_limit: int | None = None,
    ) -> ExecutionStatus:
        self._budget.check(contract.cost_estimate)
        self._repo.create_collection_run(contract)

        raw_items: list[dict[str, Any]] | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                raw_items = fetcher()
                break
            except ProviderError as exc:
                self._repo.record_collection_error(
                    error_id=f"{contract.run_id}-err-{attempt}",
                    run_id=contract.run_id,
                    stage="FETCH",
                    stage_attempt_no=attempt,
                    error_code=exc.error_code,
                    message_redacted=str(exc),
                    is_retryable=exc.is_retryable,
                )
                if not exc.is_retryable or attempt == self._max_retries:
                    self._repo.transition_run_state(
                        run_id=contract.run_id,
                        execution_status=ExecutionStatus.FAILED,
                        result_state=ResultState.NOT_EVALUATED,
                        completeness_state=CompletenessState.UNKNOWN,
                        finished_at=datetime.now(UTC),
                    )
                    return ExecutionStatus.FAILED

        assert raw_items is not None
        try:
            parsed = adapter.parse_items(
                raw_items, primary_item_limit=primary_item_limit
            )
        except ProviderError as exc:
            self._repo.record_collection_error(
                error_id=f"{contract.run_id}-parse-err",
                run_id=contract.run_id,
                stage="PARSE",
                stage_attempt_no=1,
                error_code=exc.error_code,
                message_redacted=str(exc),
                is_retryable=False,
            )
            self._repo.transition_run_state(
                run_id=contract.run_id,
                execution_status=ExecutionStatus.FAILED,
                result_state=ResultState.NOT_EVALUATED,
                completeness_state=CompletenessState.UNKNOWN,
                finished_at=datetime.now(UTC),
            )
            return ExecutionStatus.FAILED

        run_date = contract.scheduled_at_utc.strftime("%Y-%m-%d")
        self._bronze.write_jsonl(
            platform=contract.platform.value,
            market_scope=contract.market_scope.value,
            run_date=run_date,
            run_id=contract.run_id,
            items=parsed.items,
        )

        count = len(parsed.items)
        if parsed.is_truncated:
            status = ExecutionStatus.SUCCEEDED
            result_state = ResultState.HAS_DATA
            completeness = CompletenessState.PARTIAL
        elif count == 0:
            status = ExecutionStatus.SUCCEEDED
            result_state = ResultState.EMPTY
            completeness = CompletenessState.COMPLETE
        else:
            status = ExecutionStatus.SUCCEEDED
            result_state = ResultState.HAS_DATA
            completeness = CompletenessState.COMPLETE

        self._repo.transition_run_state(
            run_id=contract.run_id,
            execution_status=status,
            result_state=result_state,
            completeness_state=completeness,
            items_fetched=count,
            items_persisted=count,
            finished_at=datetime.now(UTC),
        )
        return status
