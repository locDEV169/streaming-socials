"""STI-401: Lightweight Trino HTTP v1 client for querying Silver/Gold Iceberg tables."""

from __future__ import annotations

import json
import urllib.request
from typing import Any


class TrinoQueryError(RuntimeError):
    """Raised when Trino returns an error or times out."""


def query_trino(
    sql: str,
    *,
    host: str = "localhost",
    port: int = 8082,
    user: str = "admin",
    catalog: str = "iceberg",
    schema: str = "sti_gold",
    timeout_seconds: int = 15,
) -> list[dict[str, Any]]:
    """Execute a read-only SQL query against Trino HTTP v1/statement API."""
    url = f"http://{host}:{port}/v1/statement"
    req = urllib.request.Request(
        url,
        data=sql.encode("utf-8"),
        method="POST",
        headers={
            "X-Trino-User": user,
            "X-Trino-Catalog": catalog,
            "X-Trino-Schema": schema,
        },
    )
    rows: list[list[Any]] = []
    columns: list[str] = []

    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    while True:
        if payload.get("error"):
            raise TrinoQueryError(payload["error"].get("message", "Unknown Trino error"))
        if not columns and payload.get("columns"):
            columns = [c["name"] for c in payload["columns"]]
        if payload.get("data"):
            rows.extend(payload["data"])
        next_uri = payload.get("nextUri")
        if not next_uri:
            break
        with urllib.request.urlopen(urllib.request.Request(next_uri), timeout=timeout_seconds) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

    return [dict(zip(columns, r)) for r in rows]
