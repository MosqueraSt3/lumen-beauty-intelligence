"""Daily snapshot of the studio's booking app -> DuckDB -> dbt -> clients and sales report.

Reads through the read-only role ``lumen_reader`` and pseudonymises client and staff IDs before anything is
stored (ADR 0004). Trigger with ``{"offline": true}`` to run on the synthetic fixture in ``data/demo``.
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

DATA_DIR = f"{{{{ '{PROJECT_DIR}/data/demo' if params.offline else '{PROJECT_DIR}/data' }}}}"
ENV = {
    "PYTHONPATH": f"{PROJECT_DIR}/src",
    "LUMEN_DATA_DIR": DATA_DIR,
    "LUMEN_DUCKDB_PATH": f"{DATA_DIR}/warehouse/lumen.duckdb",
}

with DAG(
    dag_id="studio_bookings",
    description="Daily snapshot of the studio's bookings, client cycle status and sales report",
    schedule="0 21 * * *",  # 21:00 America/Bogota, after the studio closes
    start_date=pendulum.datetime(2026, 12, 9, tz="America/Bogota"),
    catchup=False,
    max_active_runs=1,
    tags=["lumen", "phase-4", "bookings"],
    params={"offline": Param(False, type="boolean", description="Use the synthetic fixture")},
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "cwd": PROJECT_DIR,
        "env": ENV,
        "append_env": True,
    },
    doc_md=__doc__,
) as dag:
    extract = BashOperator(
        task_id="extract",
        bash_command=(
            f"{PYTHON} -m lumen.cli bookings extract {{{{ '--offline' if params.offline else '' }}}}"
        ),
        execution_timeout=timedelta(minutes=10),
    )
    load = BashOperator(
        task_id="load",
        bash_command=f"{PYTHON} -m lumen.cli warehouse load",
        pool=DUCKDB_POOL,
        execution_timeout=timedelta(minutes=10),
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

    extract >> load >> transform >> report
