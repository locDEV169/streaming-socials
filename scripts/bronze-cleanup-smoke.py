"""Run 7-day Bronze cleanup against Supabase Storage S3 and sti_control.object_manifests."""

from __future__ import annotations

import os
import ssl
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3  # pyright: ignore[reportMissingImports]
import pg8000.dbapi  # pyright: ignore[reportMissingImports]

from src.sti.control_plane import ControlPlaneRepository
from src.sti.storage import BronzeCleanupJob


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
        repo = ControlPlaneRepository(conn)
        cleanup = BronzeCleanupJob(s3, bucket_name=bucket)
        # Simulate +8 days so 7-day TTL objects are eligible for cleanup
        outcome = cleanup.run_cleanup_cycle(repo, now_utc=datetime.now(timezone.utc) + timedelta(days=8))
        print(f"Cleanup outcome: {outcome}")


if __name__ == "__main__":
    main()
