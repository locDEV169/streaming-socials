"""STI-105: TikTok Vietnam daily collection DAG (paused until Phase 0 STI-002)."""

from __future__ import annotations

from datetime import datetime

from airflow import DAG
from airflow.operators.python import PythonOperator

from dags.sti_common import DAILY_SCHEDULE_CRON, VN_TZ


def run_tiktok_vietnam(**context) -> None:
    """Placeholder entrypoint until TikTok provider is confirmed in Phase 0."""
    raise RuntimeError("TikTok Vietnam provider is not yet enabled (pending STI-002).")


with DAG(
    dag_id="sti_tiktok_vietnam_daily",
    start_date=datetime(2026, 12, 1, tzinfo=VN_TZ),
    schedule=DAILY_SCHEDULE_CRON,
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    tags=["sti", "phase1", "tiktok", "vietnam", "pending-provider"],
) as dag:
    PythonOperator(
        task_id="collect_tiktok_vietnam",
        python_callable=run_tiktok_vietnam,
    )
