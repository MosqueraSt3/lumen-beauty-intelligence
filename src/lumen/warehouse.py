"""Loads raw JSON Lines files into the DuckDB warehouse (schema ``raw``). dbt takes it from there.

Each dataset declares its columns explicitly. The API payload stays as ``JSON`` so a field that Google
adds, drops or leaves empty never breaks the load; parsing happens in dbt staging models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb


@dataclass(frozen=True, slots=True)
class RawDataset:
    source: str
    dataset: str
    columns: dict[str, str] = field(default_factory=dict)

    @property
    def table(self) -> str:
        return f"{self.source}__{self.dataset}"

    def files(self, raw_dir: Path) -> list[Path]:
        return sorted(raw_dir.glob(f"{self.source}/{self.dataset}/ingest_date=*/*.jsonl"))

    def glob(self, raw_dir: Path) -> str:
        return str(raw_dir / self.source / self.dataset / "ingest_date=*" / "*.jsonl")


GOOGLE_PLACES_TEXT_SEARCH = RawDataset(
    source="google_places",
    dataset="text_search",
    columns={
        "run_id": "VARCHAR",
        "fetched_at": "TIMESTAMPTZ",
        "query": "VARCHAR",
        "tile_id": "VARCHAR",
        "page": "INTEGER",
        "is_offline_fixture": "BOOLEAN",
        "response": "JSON",
    },
)
_SNAPSHOT = {"run_id": "VARCHAR", "extracted_at": "TIMESTAMPTZ"}
# Prisma stores DateTime as `timestamp without time zone` in UTC; staging converts to America/Bogota.
BOOKINGS_DB = tuple(
    RawDataset(source="bookings_db", dataset=name, columns=_SNAPSHOT | columns)
    for name, columns in {
        "bookings": {
            "booking_id": "VARCHAR",
            "client_key": "VARCHAR",
            "staff_key": "VARCHAR",
            "service_id": "VARCHAR",
            "starts_at": "TIMESTAMP",
            "ends_at": "TIMESTAMP",
            "status": "VARCHAR",
            "is_retouch": "BOOLEAN",
            "price_charged": "DECIMAL(10,2)",
            "deposit_amount": "DECIMAL(10,2)",
            "fine_amount": "DECIMAL(10,2)",
            "source": "VARCHAR",
            "created_at": "TIMESTAMP",
            "updated_at": "TIMESTAMP",
        },
        "clients": {"client_key": "VARCHAR", "created_at": "TIMESTAMP", "is_erased": "BOOLEAN"},
        "staff": {
            "staff_key": "VARCHAR",
            "is_active": "BOOLEAN",
            "is_partner": "BOOLEAN",
            "commission_pct": "DECIMAL(5,2)",
            "created_at": "TIMESTAMP",
        },
        "services": {
            "service_id": "VARCHAR",
            "category_id": "VARCHAR",
            "service_name": "VARCHAR",
            "duration_minutes": "INTEGER",
            "price": "DECIMAL(10,2)",
            "retouch_price": "DECIMAL(10,2)",
            "retouch_interval_days": "INTEGER",
            "requires_patch_test": "BOOLEAN",
            "is_active": "BOOLEAN",
            "created_at": "TIMESTAMP",
        },
        "service_categories": {
            "category_id": "VARCHAR",
            "category_name": "VARCHAR",
            "slug": "VARCHAR",
            "display_order": "INTEGER",
        },
        "availability_slots": {
            "slot_id": "VARCHAR",
            "staff_key": "VARCHAR",
            "slot_date": "DATE",
            "start_time": "VARCHAR",
            "end_time": "VARCHAR",
            "is_blocked": "BOOLEAN",
        },
        "financial_reports": {
            "report_id": "VARCHAR",
            "year": "INTEGER",
            "month": "INTEGER",
            "period": "INTEGER",
        },
        "daily_incomes": {
            "report_id": "VARCHAR",
            "staff_key": "VARCHAR",
            "income_date": "DATE",
            "amount": "DECIMAL(12,2)",
        },
        "report_expenses": {"expense_id": "VARCHAR", "report_id": "VARCHAR", "amount": "DECIMAL(12,2)"},
        "report_configs": {
            "report_id": "VARCHAR",
            "savings_pct": "DECIMAL(5,2)",
            "reinvestment_pct": "DECIMAL(5,2)",
            "supplies_pct": "DECIMAL(5,2)",
            "supplies_balance": "DECIMAL(12,2)",
            "supplies_deductions": "DECIMAL(12,2)",
        },
        "reviews": {
            "review_id": "VARCHAR",
            "staff_key": "VARCHAR",
            "booking_id": "VARCHAR",
            "rating": "INTEGER",
            "is_visible": "BOOLEAN",
            "created_at": "TIMESTAMP",
        },
    }.items()
)
DANE_POPULATION = RawDataset(
    source="dane",
    dataset="population",
    columns={
        "run_id": "VARCHAR",
        "extracted_at": "TIMESTAMPTZ",
        "source_sha256": "VARCHAR",
        "municipality_code": "VARCHAR",
        "municipality": "VARCHAR",
        "department": "VARCHAR",
        "year": "INTEGER",
        "area": "VARCHAR",
        "sex": "VARCHAR",
        "age": "INTEGER",
        "population": "INTEGER",
    },
)
UMAMI = (
    RawDataset(
        source="umami",
        dataset="daily_stats",
        columns=_SNAPSHOT
        | {
            "day": "DATE",
            "pageviews": "INTEGER",
            "visitors": "INTEGER",
            "visits": "INTEGER",
            "bounces": "INTEGER",
            "totaltime": "INTEGER",
        },
    ),
    RawDataset(
        source="umami",
        dataset="daily_metrics",
        columns=_SNAPSHOT | {"day": "DATE", "metric": "VARCHAR", "name": "VARCHAR", "count": "INTEGER"},
    ),
)
SEARCH_CONSOLE = RawDataset(
    source="search_console",
    dataset="daily",
    columns=_SNAPSHOT
    | {
        "site": "VARCHAR",
        "day": "DATE",
        "dimension": "VARCHAR",
        "value": "VARCHAR",
        "clicks": "INTEGER",
        "impressions": "INTEGER",
        "position": "DOUBLE",
    },
)
GOOGLE_BUSINESS = (
    RawDataset(
        source="google_business",
        dataset="daily_metrics",
        columns=_SNAPSHOT | {"location": "VARCHAR", "day": "DATE", "metric": "VARCHAR", "value": "INTEGER"},
    ),
    RawDataset(
        source="google_business",
        dataset="search_keywords",
        columns=_SNAPSHOT
        | {
            "location": "VARCHAR",
            "month": "DATE",
            "keyword": "VARCHAR",
            "impressions": "INTEGER",
            "below_threshold": "BOOLEAN",
        },
    ),
    RawDataset(
        source="google_business",
        dataset="reviews",
        columns=_SNAPSHOT
        | {
            "location": "VARCHAR",
            "review_id": "VARCHAR",
            "stars": "INTEGER",
            "created_at": "TIMESTAMP",
            "updated_at": "TIMESTAMP",
        },
    ),
)
INSTAGRAM = (
    RawDataset(
        source="instagram",
        dataset="account_daily",
        columns=_SNAPSHOT | {"account_id": "VARCHAR", "day": "DATE", "metric": "VARCHAR", "value": "INTEGER"},
    ),
    RawDataset(
        source="instagram",
        dataset="profile",
        columns=_SNAPSHOT
        | {
            "account_id": "VARCHAR",
            "username": "VARCHAR",
            "followers": "INTEGER",
            "follows": "INTEGER",
            "posts": "INTEGER",
        },
    ),
    RawDataset(
        source="instagram",
        dataset="posts",
        columns=_SNAPSHOT
        | {
            "account_id": "VARCHAR",
            "media_id": "VARCHAR",
            "media_type": "VARCHAR",
            "product_type": "VARCHAR",
            "posted_at": "TIMESTAMP",
            "permalink": "VARCHAR",
            "reach": "INTEGER",
            "views": "INTEGER",
            "likes": "INTEGER",
            "comments": "INTEGER",
            "saved": "INTEGER",
            "shares": "INTEGER",
            "total_interactions": "INTEGER",
            "replies": "INTEGER",
        },
    ),
    RawDataset(
        source="instagram",
        dataset="follower_demographics",
        columns=_SNAPSHOT
        | {"account_id": "VARCHAR", "breakdown": "VARCHAR", "segment": "VARCHAR", "followers": "INTEGER"},
    ),
)
# Google Places content is never loaded into the persistent warehouse; lumen.competition loads it into a
# temporary one (ADR 0006).
DATASETS = (*BOOKINGS_DB, DANE_POPULATION, *UMAMI, SEARCH_CONSOLE, *GOOGLE_BUSINESS, *INSTAGRAM)


def load_raw(
    warehouse_path: Path, raw_dir: Path, datasets: tuple[RawDataset, ...] = DATASETS
) -> dict[str, int]:
    """Rebuild every ``raw.<table>`` from its files. Idempotent: running it twice gives the same tables."""
    warehouse_path.parent.mkdir(parents=True, exist_ok=True)
    loaded: dict[str, int] = {}
    with duckdb.connect(str(warehouse_path)) as con:
        con.execute("create schema if not exists raw")
        for ds in datasets:
            if not ds.files(raw_dir):
                continue
            # Table names come from the fixed DATASETS allow-list, never from user input.
            con.execute(
                f"""
                create or replace table raw.{ds.table} as
                select * exclude (filename), filename as _source_file, current_timestamp as _loaded_at
                from read_json(
                    ?, format = 'newline_delimited', columns = ?,
                    filename = true, hive_partitioning = true
                )
                """,  # noqa: S608
                [ds.glob(raw_dir), ds.columns],
            )
            row = con.execute(f"select count(*) from raw.{ds.table}").fetchone()  # noqa: S608
            loaded[ds.table] = int(row[0]) if row else 0
    return loaded
