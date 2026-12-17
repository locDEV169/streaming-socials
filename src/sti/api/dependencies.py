"""Shared API dependencies and Trino error handling."""

from __future__ import annotations

from fastapi import HTTPException

from src.sti.api.trino_client import TrinoQueryError, query_trino


def safe_trino(sql: str, schema: str = "sti_gold") -> list[dict]:
    """Execute a Trino query and map upstream errors to HTTP 502/503."""
    try:
        return query_trino(sql, schema=schema)
    except TrinoQueryError as exc:
        raise HTTPException(status_code=502, detail=f"Trino query failed: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Trino unavailable: {exc}") from exc
