"""STI-105: Instagram Global daily collection DAG (Yugenox + Dami POC comparison)."""

from __future__ import annotations

from datetime import datetime

from airflow import DAG
from airflow.operators.python import PythonOperator

from dags.sti_common import DAILY_SCHEDULE_CRON, VN_TZ


def run_yugenox_global(**context) -> None:
    """Entrypoint for Yugenox Instagram Global collection."""
    _ = context["logical_date"]


def run_dami_poc_comparison(**context) -> None:
    """Entrypoint for Dami Studio 7-day pilot comparison."""
    _ = context["logical_date"]


with DAG(
    dag_id="sti_instagram_global_daily",
    start_date=datetime(2026, 12, 1, tzinfo=VN_TZ),
    schedule=DAILY_SCHEDULE_CRON,
    catchup=False,
    max_active_runs=1,
    tags=["sti", "phase1", "instagram", "global"],
) as dag:
    yugenox_task = PythonOperator(
        task_id="collect_yugenox_global",
        python_callable=run_yugenox_global,
    )
    dami_task = PythonOperator(
        task_id="collect_dami_poc_comparison",
        python_callable=run_dami_poc_comparison,
    )
    [yugenox_task, dami_task]
