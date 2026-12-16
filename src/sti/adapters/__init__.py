"""Provider adapters isolating external scraper schemas from STI contracts."""

from src.sti.adapters.apify_client import ApifyActorFetcher
from src.sti.adapters.base import AdapterFetchResult, BaseProviderAdapter, ProviderError
from src.sti.adapters.instagram import (
    ApifyInstagramSearchAdapter,
    DamiInstagramTrendsAdapter,
    YugenoxInstagramTrendsAdapter,
)

__all__ = [
    "AdapterFetchResult",
    "ApifyActorFetcher",
    "ApifyInstagramSearchAdapter",
    "BaseProviderAdapter",
    "DamiInstagramTrendsAdapter",
    "ProviderError",
    "YugenoxInstagramTrendsAdapter",
]
