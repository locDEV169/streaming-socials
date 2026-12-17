"""Base types and error contracts for provider adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class ProviderError(RuntimeError):
    """Normalized provider error with retryability classification."""

    def __init__(self, error_code: str, message: str, *, is_retryable: bool) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.is_retryable = is_retryable


@dataclass(frozen=True)
class AdapterFetchResult:
    """Normalized output from a provider adapter."""

    items: list[dict[str, Any]]
    is_truncated: bool = False
    truncation_reason: str | None = None
    dataset_id: str | None = None


class BaseProviderAdapter(Protocol):
    """Protocol implemented by all STI provider adapters."""

    provider_name: str
    actor_version: str

    def parse_items(
        self,
        raw_items: list[dict[str, Any]],
        *,
        primary_item_limit: int | None = None,
        dataset_id: str | None = None,
    ) -> AdapterFetchResult: ...
