"""STI-105: Instagram Global daily collection DAG (Yugenox + Dami POC comparison)."""

from __future__ import annotations

from datetime import datetime

from airflow.models import DAG  # type: ignore
from airflow.operators.python import PythonOperator  # type: ignore

from dags.sti_common import (
    DAILY_SCHEDULE_CRON,
    VN_TZ,
    run_enrichment_and_intelligence,
    run_gold_build_and_score,
    run_maintenance_and_retention,
    run_silver_normalize_and_quality,
)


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
    silver_task = PythonOperator(
        task_id="silver_normalize_and_quality",
        python_callable=run_silver_normalize_and_quality,
    )
    gold_task = PythonOperator(
        task_id="gold_build_and_score",
        python_callable=run_gold_build_and_score,
    )
    enrichment_task = PythonOperator(
        task_id="enrichment_and_intelligence",
        python_callable=run_enrichment_and_intelligence,
    )
    maintenance_task = PythonOperator(
        task_id="maintenance_and_retention",
        python_callable=run_maintenance_and_retention,
    )
    (
        [yugenox_task, dami_task]
        >> silver_task
        >> gold_task
        >> enrichment_task
        >> maintenance_task
    )
