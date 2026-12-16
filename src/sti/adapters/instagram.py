"""Instagram provider adapters (yugenox, apify search, dami_studio)."""

from __future__ import annotations

import hashlib
from typing import Any, Optional
from urllib.parse import urlsplit, urlunsplit

from src.sti.adapters.base import AdapterFetchResult, ProviderError


def _require_keys(
    item: dict[str, Any], required_keys: tuple[str, ...], actor: str
) -> None:
    missing = [key for key in required_keys if key not in item or item[key] is None]
    if missing:
        raise ProviderError(
            "SCHEMA_DRIFT",
            f"{actor} item missing required keys: {', '.join(missing)}",
            is_retryable=False,
        )


def _apply_limit(
    items: list[dict[str, Any]],
    primary_item_limit: Optional[int],  # noqa: UP045
    dataset_id: Optional[str],  # noqa: UP045
) -> AdapterFetchResult:
    if primary_item_limit is not None and len(items) >= primary_item_limit:
        return AdapterFetchResult(
            items=items[:primary_item_limit],
            is_truncated=True,
            truncation_reason="PRIMARY_ITEM_LIMIT_REACHED",
            dataset_id=dataset_id,
        )
    return AdapterFetchResult(items=items, is_truncated=False, dataset_id=dataset_id)


def canonical_external_id(item: dict[str, Any]) -> str:
    """Return a deterministic external ID without using section or rank."""
    for key in ("id", "postId"):
        val = item.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()

    for key in ("url", "postUrl"):
        raw_url = item.get(key)
        if raw_url is not None and str(raw_url).strip():
            parts = urlsplit(str(raw_url).strip())
            clean_path = parts.path.rstrip("/")
            return urlunsplit(
                (parts.scheme.lower(), parts.netloc.lower(), clean_path, "", "")
            )

    return f"{item.get('kind', '')}:{item.get('keyword', '')}"


def build_observation_id(snapshot_id: str, source_id: str, item: dict[str, Any]) -> str:
    """Build deterministic observation_id from (snapshot_id, source_id, canonical_external_id)."""
    ext_id = canonical_external_id(item)
    payload = f"{snapshot_id}|{source_id}|{ext_id}".encode("utf-8")  # noqa: UP012
    return hashlib.sha256(payload).hexdigest()


class YugenoxInstagramTrendsAdapter:
    """Adapter for yugenox/instagram-trends-scraper (Global production)."""

    provider_name = "apify"
    actor_version = "yugenox/instagram-trends-scraper"

    def parse_items(
        self,
        raw_items: list[dict[str, Any]],
        *,
        primary_item_limit: Optional[int] = None,  # noqa: UP045
        dataset_id: Optional[str] = None,  # noqa: UP045
    ) -> AdapterFetchResult:
        normalized: list[dict[str, Any]] = []
        for item in raw_items:
            _require_keys(item, ("url",), self.actor_version)
            normalized.append(
                {
                    "external_id": str(item.get("id") or item["url"]),
                    "url": str(item["url"]),
                    "keyword": item.get("keyword"),
                    "display_name": item.get("displayName"),
                    "kind": item.get("kind"),
                    "section": item.get("section"),
                    "section_title": item.get("sectionTitle"),
                    "rank": item.get("rank"),
                    "post_count": item.get("postCount"),
                    "thumbnail_url": item.get("thumbnailUrl"),
                    "scraped_at": item.get("scrapedAt"),
                }
            )
        return _apply_limit(normalized, primary_item_limit, dataset_id)


class ApifyInstagramSearchAdapter:
    """Adapter for apify/instagram-search-scraper (VN_DISCOVERY)."""

    provider_name = "apify"
    actor_version = "apify/instagram-search-scraper"

    def parse_items(
        self,
        raw_items: list[dict[str, Any]],
        *,
        primary_item_limit: Optional[int] = None,  # noqa: UP045
        dataset_id: Optional[str] = None,  # noqa: UP045
    ) -> AdapterFetchResult:
        normalized: list[dict[str, Any]] = []
        for item in raw_items:
            _require_keys(item, ("id", "name"), self.actor_version)
            normalized.append(
                {
                    "external_id": str(item["id"]),
                    "name": str(item["name"]),
                    "url": item.get("url"),
                    "posts_count": item.get("postsCount"),
                }
            )
        return _apply_limit(normalized, primary_item_limit, dataset_id)


class DamiInstagramTrendsAdapter:
    """Adapter for dami_studio/instagram-trends-scraper (POC comparison)."""

    provider_name = "apify"
    actor_version = "dami_studio/instagram-trends-scraper"

    def parse_items(
        self,
        raw_items: list[dict[str, Any]],
        *,
        primary_item_limit: Optional[int] = None,  # noqa: UP045
        dataset_id: Optional[str] = None,  # noqa: UP045
    ) -> AdapterFetchResult:
        normalized: list[dict[str, Any]] = []
        for item in raw_items:
            _require_keys(item, ("postId", "postUrl"), self.actor_version)
            normalized.append(
                {
                    "external_id": str(item["postId"]),
                    "url": str(item["postUrl"]),
                    "caption": item.get("caption"),
                    "views_count": item.get("viewsCount"),
                }
            )
        return _apply_limit(normalized, primary_item_limit, dataset_id)
