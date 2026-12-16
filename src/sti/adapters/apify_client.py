"""HTTP client for running Apify actors and normalizing transport errors."""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from src.sti.adapters.base import ProviderError


class ApifyActorFetcher:
    """Calls Apify run-sync-get-dataset-items and maps HTTP errors to ProviderError."""

    def __init__(self, api_token: str, *, base_url: str = "https://api.apify.com/v2", timeout_s: int = 120) -> None:
        if not api_token or not api_token.strip():
            raise ValueError("api_token must be non-empty.")
        self._token = api_token.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s

    def fetch(self, actor_id: str, actor_input: dict[str, Any]) -> list[dict[str, Any]]:
        """Run an Apify actor synchronously and return dataset items."""
        encoded_actor = quote(actor_id.replace("/", "~"), safe="~")
        url = f"{self._base_url}/acts/{encoded_actor}/run-sync-get-dataset-items?token={self._token}"
        body = json.dumps(actor_input).encode("utf-8")
        req = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")

        try:
            with urlopen(req, timeout=self._timeout_s) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                if not isinstance(data, list):
                    raise ProviderError("SCHEMA_DRIFT", "Expected list response from Apify", is_retryable=False)
                return data
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise ProviderError("AUTH_ERROR", f"Apify auth failed ({exc.code})", is_retryable=False) from exc
            if exc.code == 429:
                raise ProviderError("RATE_LIMIT", "Apify rate limit exceeded (429)", is_retryable=True) from exc
            if exc.code >= 500:
                raise ProviderError("TRANSIENT_HTTP", f"Apify server error ({exc.code})", is_retryable=True) from exc
            raise ProviderError("BAD_REQUEST", f"Apify client error ({exc.code})", is_retryable=False) from exc
        except URLError as exc:
            raise ProviderError("NETWORK_ERROR", f"Apify network error: {exc.reason}", is_retryable=True) from exc
