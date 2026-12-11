"""Verify Supabase Storage S3 (sti-bronze) put / list / get / delete using boto3."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import boto3


def load_dotenv(env_path: Path) -> None:
    """Minimal .env loader (no external dependency required)."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root / ".env")

    endpoint_url = require_env("SUPABASE_S3_ENDPOINT_URL")
    access_key = require_env("SUPABASE_S3_ACCESS_KEY_ID")
    secret_key = require_env("SUPABASE_S3_SECRET_ACCESS_KEY")
    region = os.getenv("S3_REGION", "us-east-1").strip() or "us-east-1"
    bucket = os.getenv("BRONZE_BUCKET", "sti-bronze").strip() or "sti-bronze"

    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )

    test_key = "_healthcheck/verify-bronze-s3.jsonl"
    payload = b'{"ok":true,"source":"verify-bronze-s3"}\n'
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    print(f"1. PUT {bucket}/{test_key} ...")
    s3.put_object(Bucket=bucket, Key=test_key, Body=payload)

    print(f"2. LIST {bucket} prefix='_healthcheck/' ...")
    listed = s3.list_objects_v2(Bucket=bucket, Prefix="_healthcheck/")
    keys = [obj["Key"] for obj in listed.get("Contents", [])]
    assert test_key in keys, f"Expected {test_key} in {keys}"

    print(f"3. GET {bucket}/{test_key} & verify sha256 ...")
    body = s3.get_object(Bucket=bucket, Key=test_key)["Body"].read()
    actual_sha256 = hashlib.sha256(body).hexdigest()
    assert actual_sha256 == expected_sha256, f"Checksum mismatch: {actual_sha256} != {expected_sha256}"

    print(f"4. DELETE {bucket}/{test_key} ...")
    s3.delete_object(Bucket=bucket, Key=test_key)

    print("SUCCESS: Supabase Storage S3 put / list / get / delete verified.")


if __name__ == "__main__":
    main()
