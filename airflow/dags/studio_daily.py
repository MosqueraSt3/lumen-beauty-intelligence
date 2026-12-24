"""Every night: the studio's bookings and its marketing sources -> DuckDB -> dbt -> report and serving layer.

Sources (ADR 0004, 0010):

- **bookings**: the booking app through the read-only role ``lumen_reader`` and the SSH tunnel that
  ``make tunnel-autostart`` keeps open on the host; client and staff IDs are pseudonymised before storage.
- **umami**: landing page visits (share link).
- **search_console**: Google searches that show the website and the Instagram and TikTok profiles.
- **google_business**: Maps and Search views, actions, search terms and review stars.
- **instagram**: account reach and counts, posts with their counts, followers and their demographics.

A failed source does not stop the others: load and dbt run on whatever was read, and the run is marked
failed so the missing source shows up in Airflow. The serving layer (``data/serving``) feeds the dashboard and
the weekly content brief (ADR 0005, 0009). Trigger with ``{"offline": true}`` to run on fictional fixtures in
``data/demo``.
"""

from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PROJECT_DIR = "/opt/project"
PYTHON = "/opt/lumen-venv/bin/python"
DBT = "/opt/lumen-venv/bin/dbt"
DBT_ARGS = "--project-dir dbt --profiles-dir dbt --exclude tag:google_places"
DUCKDB_POOL = "duckdb"  # one slot: DuckDB allows a single writer
OFFLINE = "{{ '--offline' if params.offline else '' }}"

DATA_DIR = f"{{{{ '{PROJECT_DIR}/data/demo' if params.offline else '{PROJECT_DIR}/data' }}}}"
ENV = {
    "PYTHONPATH": f"{PROJECT_DIR}/src",
    "LUMEN_DATA_DIR": DATA_DIR,
    "LUMEN_DUCKDB_PATH": f"{DATA_DIR}/warehouse/lumen.duckdb",
}

# task id -> CLI command. Each one only writes new raw files, so they can run side by side.
SOURCES = {
    "bookings": "bookings extract",
    "umami": "umami extract",
    "search_console": "search-console extract",
    "google_business": "google-business extract",
    "instagram": "instagram extract",
}

with DAG(
    dag_id="studio_daily",
    description="Nightly bookings and marketing sources, client cycle status, report and serving layer",
    schedule="0 21 * * *",  # 21:00 America/Bogota, after the studio closes
    start_date=pendulum.datetime(2026, 12, 23, tz="America/Bogota"),
    catchup=False,
    max_active_runs=1,
    tags=["lumen", "bookings", "marketing"],
    params={"offline": Param(False, type="boolean", description="Use the fictional fixtures")},
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "cwd": PROJECT_DIR,
        "env": ENV,
        "append_env": True,
    },
    doc_md=__doc__,
) as dag:
    extracts = [
        BashOperator(
            task_id=task_id,
            bash_command=f"{PYTHON} -m lumen.cli {command} {OFFLINE}",
            execution_timeout=timedelta(minutes=10),
        )
        for task_id, command in SOURCES.items()
    ]
    load = BashOperator(
        task_id="load",
        bash_command=f"{PYTHON} -m lumen.cli warehouse load",
        pool=DUCKDB_POOL,
        execution_timeout=timedelta(minutes=10),
        trigger_rule="all_done",  # a missing source must not hide the others
    )
    transform = BashOperator(
        task_id="transform",
        bash_command=f"{DBT} build {DBT_ARGS}",
        pool=DUCKDB_POOL,
        execution_timeout=timedelta(minutes=20),
    )
    report = BashOperator(
        task_id="report",
        bash_command=f"{PYTHON} -m lumen.cli report clients",
        pool=DUCKDB_POOL,
        execution_timeout=timedelta(minutes=5),
    )
    serving = BashOperator(
        task_id="serving",
        bash_command=f"{PYTHON} -m lumen.cli export serving",
        pool=DUCKDB_POOL,
        execution_timeout=timedelta(minutes=5),
    )

    extracts >> load >> transform >> [report, serving]
