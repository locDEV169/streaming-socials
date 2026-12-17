"""Clear test data merged by verify-local-pipeline.py from local Trino Iceberg tables."""

from __future__ import annotations

import argparse
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description="Clear test data from local Trino Iceberg tables.")
    parser.add_argument("--run-id", default="local-run-001", help="Run ID to delete (default: local-run-001).")
    parser.add_argument("--all", action="store_true", help="Delete ALL rows from Silver & Gold test tables.")
    args = parser.parse_args()

    if args.all:
        sql = """
DELETE FROM iceberg.sti_silver.trend_observations;
DELETE FROM iceberg.sti_gold.trend_snapshots;
"""
    else:
        sql = f"""
DELETE FROM iceberg.sti_silver.trend_observations WHERE run_id = '{args.run_id}';
DELETE FROM iceberg.sti_gold.trend_snapshots WHERE contains(run_ids, '{args.run_id}');
"""

    subprocess.run(
        ["docker", "exec", "-i", "sti-trino", "trino", "--catalog", "iceberg"],
        input=sql,
        text=True,
        check=True,
    )
    print("[TRINO] Cleared test data successfully.")


if __name__ == "__main__":
    main()
