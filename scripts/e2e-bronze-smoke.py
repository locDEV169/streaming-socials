"""End-to-end smoke test for Bronze layer: PostgreSQL (sti_control) + S3 (sti-bronze) + 7-day cleanup."""

from __future__ import annotations

import os
import ssl
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3  # pyright: ignore[reportMissingImports]
import pg8000.dbapi  # pyright: ignore[reportMissingImports]

from src.sti.contracts import (
    CanonicalRunContract,
    CollectionMode,
    MarketScope,
    ObservationWindow,
    Platform,
    SourceType,
)
from src.sti.control_plane import ControlPlaneRepository
from src.sti.storage import BronzeCleanupJob, BronzeWriter


def load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require_any_env(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    raise RuntimeError(f"Missing required environment variable: {' or '.join(names)}")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root / ".env")

    db_url = require_any_env("DATABASE_URL")
    s3 = boto3.client(
        "s3",
        endpoint_url=require_any_env("SUPABASE_S3_ENDPOINT_URL", "S3_ENDPOINT_URL"),
        region_name=os.getenv("S3_REGION", "us-east-1").strip() or "us-east-1",
        aws_access_key_id=require_any_env("SUPABASE_S3_ACCESS_KEY_ID", "AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=require_any_env("SUPABASE_S3_SECRET_ACCESS_KEY", "AWS_SECRET_ACCESS_KEY"),
    )
    bucket = os.getenv("BRONZE_BUCKET", "sti-bronze").strip() or "sti-bronze"

    run_id = str(uuid.uuid4())
    source_id = "00000000-0000-4000-8000-000000000001"
    source_config_id = "00000000-0000-4000-8000-000000000002"
    now = datetime.now(timezone.utc)
    expired_write_time = now - timedelta(days=8)

    parsed = urlparse(db_url)
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    with pg8000.dbapi.connect(
        host=parsed.hostname,
        port=parsed.port or 5432,
        user=unquote(parsed.username or ""),
        password=unquote(parsed.password or ""),
        database=(parsed.path or "/postgres").lstrip("/"),
        ssl_context=ssl_ctx,
    ) as conn:
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT INTO sti_control.sources (source_id, provider, source_name, platform, source_type, mode)
                VALUES (%s, 'apify', 'smoke-test', 'instagram', 'TREND_FEED', 'PRIMARY')
                ON CONFLICT (source_id) DO NOTHING
                """,
                (source_id,),
            )
            cur.execute(
                """
                INSERT INTO sti_control.source_configs (
                    source_config_id, source_id, market_scope, config_version,
                    schedule_cron, schedule_timezone, config_fingerprint
                )
                VALUES (%s, %s, 'GLOBAL', 1, '0 15 * * *', 'Asia/Ho_Chi_Minh', 'sha256:smoke')
                ON CONFLICT (source_config_id) DO NOTHING
                """,
                (source_config_id, source_id),
            )
        finally:
            cur.close()
        conn.commit()

        repo = ControlPlaneRepository(conn)
        contract = CanonicalRunContract(
            run_id=run_id,
            logical_run_key=str(uuid.uuid4()),
            attempt_no=1,
            source_id=source_id,
            source_config_id=source_config_id,
            platform=Platform.INSTAGRAM,
            source_type=SourceType.TREND_FEED,
            mode=CollectionMode.PRIMARY,
            market_scope=MarketScope.GLOBAL,
            observation_window=ObservationWindow(now - timedelta(days=1), now),
            scheduled_at_utc=now,
            schema_version="1.0.0",
            provider="apify",
            actor_version="smoke-test",
            config_fingerprint="sha256:smoke",
        )
        repo.create_collection_run(contract)

        writer = BronzeWriter(s3, repo, bucket_name=bucket, ttl_days=7)
        write_res = writer.write_jsonl(
            platform="INSTAGRAM",
            market_scope="GLOBAL",
            run_date=now.strftime("%Y-%m-%d"),
            run_id=run_id,
            items=[{"id": "smoke-1", "url": "https://instagram.com/p/smoke-1"}],
            now_utc=now,
        )
        print(f"1. Wrote Bronze object & manifest: {write_res.object_key}")

        cleanup = BronzeCleanupJob(s3, bucket_name=bucket)
        outcome = cleanup.run_cleanup_cycle(repo, now_utc=now + timedelta(days=8))
        print(f"2. Cleanup outcome: {outcome}")
        assert write_res.object_key in outcome["deleted"], (
            "Expected smoke object to be deleted"
        )

    print("SUCCESS: Bronze E2E write + manifest + 7-day cleanup verified on Supabase.")


if __name__ == "__main__":
    main()
