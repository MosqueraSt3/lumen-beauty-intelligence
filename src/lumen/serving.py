"""Serving layer: an allowlist of marts exported to Parquet for the dashboard.

The dashboard never reads the warehouse file itself, so it does not depend on DuckDB's storage format, and
it only ever sees what is listed here. Client and staff keys are dropped: the dashboard works on aggregates.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb


@dataclass(frozen=True, slots=True)
class Export:
    name: str
    relation: str
    exclude: tuple[str, ...] = ()


EXPORTS: tuple[Export, ...] = (
    Export("bookings", "marts.fct_bookings", exclude=("client_key", "staff_key")),
    Export("monthly_revenue", "marts.agg_monthly_revenue"),
    Export("retention_by_family", "marts.agg_retention_by_family"),
    Export("clients_by_status", "marts.agg_clients_by_status"),
    Export("cross_sell", "marts.agg_cross_sell"),
    Export("satisfaction", "marts.agg_satisfaction_by_family"),
    Export("service_profitability", "marts.agg_service_profitability"),
    Export("finance_by_fortnight", "marts.agg_finance_by_fortnight"),
    Export("weekly_demand", "marts.agg_weekly_demand"),
    Export("campaign_calendar", "marts.mart_campaign_calendar"),
    Export("month_part_effect", "marts.agg_month_part_effect"),
    Export("event_uplift", "marts.agg_event_uplift"),
    Export("market_size", "marts.agg_market_size"),
)


def export_serving(warehouse_path: Path, output_dir: Path) -> dict[str, int]:
    """Write each export to ``<output_dir>/<name>.parquet``; returns row counts. Missing marts are skipped."""
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with duckdb.connect(str(warehouse_path), read_only=True) as con:
        existing = {
            f"{schema}.{table}"
            for schema, table in con.execute(
                "select table_schema, table_name from information_schema.tables"
            ).fetchall()
        }
        for export in EXPORTS:
            if export.relation not in existing:
                continue
            columns = "* exclude (" + ", ".join(export.exclude) + ")" if export.exclude else "*"
            target = output_dir / f"{export.name}.parquet"
            tmp = target.with_suffix(".parquet.tmp")
            # Relations and paths come from the EXPORTS allowlist, never from user input.
            con.execute(
                f"copy (select {columns} from {export.relation}) to '{tmp}' (format parquet)"  # noqa: S608
            )
            tmp.replace(target)
            row = con.execute(f"select count(*) from read_parquet('{target}')").fetchone()  # noqa: S608
            counts[export.name] = int(row[0]) if row else 0
    return counts
