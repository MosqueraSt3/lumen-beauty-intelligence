# 0001 — Local-first stack: Python, DuckDB, dbt and Airflow

- Status: accepted
- Date: 2026-12-09

## Context

Lumen serves one small studio and must cost nothing until it proves its value. It is also a portfolio
project for data engineering roles, so it should use the tools those roles use, with production habits.

## Decision

- **Ingestion in Python** (httpx, tenacity, pydantic-settings, typer), packaged and managed with uv.
- **DuckDB** as the warehouse: a single file, no server, fast enough for millions of rows.
- **dbt** for every transformation, in staging → intermediate → marts layers, with tests, contracts and docs.
- **Airflow 3 in Docker** for scheduling, with project dependencies in their own virtualenv.
- **Raw data as immutable JSON Lines** files partitioned by ingestion date; the warehouse is always rebuilt from them.

## Consequences

- Zero infrastructure cost; everything runs on a laptop.
- Moving to the cloud later means changing the dbt adapter and the storage path (for example S3 plus
  Databricks or MotherDuck), not the models.
- DuckDB allows one writer at a time, so pipeline steps run sequentially (`max_active_runs=1`).
