"""STI-105: Instagram Vietnam (VN_DISCOVERY) daily collection DAG."""

from __future__ import annotations

from datetime import datetime

from airflow import DAG
from airflow.operators.python import PythonOperator

from dags.sti_common import DAILY_SCHEDULE_CRON, VN_TZ


def run_apify_vn_discovery(**context) -> None:
    """Entrypoint for Apify Instagram Search VN_DISCOVERY collection."""
    _ = context["logical_date"]


with DAG(
    dag_id="sti_instagram_vietnam_daily",
    start_date=datetime(2026, 12, 1, tzinfo=VN_TZ),
    schedule=DAILY_SCHEDULE_CRON,
    catchup=False,
    max_active_runs=1,
    tags=["sti", "phase1", "instagram", "vietnam"],
) as dag:
    PythonOperator(
        task_id="collect_apify_vn_discovery",
        python_callable=run_apify_vn_discovery,
    )
