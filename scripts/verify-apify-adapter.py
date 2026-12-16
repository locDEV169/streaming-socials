"""Live smoke test for ApifyActorFetcher + YugenoxInstagramTrendsAdapter (3 items)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.sti.adapters import ApifyActorFetcher, YugenoxInstagramTrendsAdapter


def load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root / ".env")

    token = os.getenv("APIFY_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing APIFY_API_TOKEN in .env")

    actor_id = "yugenox/instagram-trends-scraper"
    print(f"1. Calling Apify actor: {actor_id} (resultsLimit=3) ...")
    fetcher = ApifyActorFetcher(token)
    raw_items = fetcher.fetch(actor_id, {"resultsLimit": 3})
    print(f"   Received {len(raw_items)} raw items.")
    if raw_items:
        print(f"   Raw keys: {sorted(raw_items[0].keys())}")

    print("2. Parsing with YugenoxInstagramTrendsAdapter ...")
    parsed = YugenoxInstagramTrendsAdapter().parse_items(raw_items, primary_item_limit=3)
    print(f"   Parsed {len(parsed.items)} items (is_truncated={parsed.is_truncated}).")
    if parsed.items:
        print("   First parsed item:")
        print(json.dumps(parsed.items[0], indent=2, ensure_ascii=False))

    print("SUCCESS: Live Apify actor call + adapter parse verified.")


if __name__ == "__main__":
    main()
