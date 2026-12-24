"""Full-snapshot extraction from the studio's booking app (PostgreSQL), pseudonymised before it is stored.

Privacy has three layers (ADR 0004):

1. The database role ``lumen_reader`` only has column-level SELECT grants on non-personal columns.
2. Every query below lists its columns explicitly; there is no ``select *``.
3. Client and staff IDs are replaced by a keyed HMAC before anything is written to disk, so raw files and
   the warehouse never hold an ID that points back to a person in the app.

The data is small (hundreds of bookings), so each run takes a full snapshot of every table. Staging models
read the latest snapshot; older ones stay as history.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row


@dataclass(frozen=True, slots=True)
class ExtractSpec:
    table: str
    query: LiteralString
    pseudonymise: tuple[str, ...] = ()


SPECS: tuple[ExtractSpec, ...] = (
    ExtractSpec(
        table="bookings",
        query="""
            select id::text as booking_id, client_id::text as client_key, staff_id::text as staff_key,
                   service_id::text as service_id, starts_at, ends_at, status::text as status, is_retouch,
                   price_charged, deposit_amount, fine_amount, source::text as source, created_at, updated_at
            from bookings
        """,
        pseudonymise=("client_key", "staff_key"),
    ),
    ExtractSpec(
        table="clients",
        query="""
            select id::text as client_key, created_at, anonymized_at is not null as is_erased
            from users where role = 'CLIENT'
        """,
        pseudonymise=("client_key",),
    ),
    ExtractSpec(
        table="staff",
        query="select id::text as staff_key, is_active, is_partner, commission_pct, created_at from staff",
        pseudonymise=("staff_key",),
    ),
    ExtractSpec(
        table="services",
        query="""
            select id::text as service_id, category_id::text as category_id, name as service_name,
                   duration_minutes, price, retouch_price, retouch_interval_days, requires_patch_test,
                   is_active, created_at
            from services
        """,
    ),
    ExtractSpec(
        table="service_categories",
        query="""
            select id::text as category_id, name as category_name, slug, display_order
            from service_categories
        """,
    ),
    ExtractSpec(
        table="availability_slots",
        query="""
            select id::text as slot_id, staff_id::text as staff_key, slot_date, start_time, end_time,
                   is_blocked
            from availability_slots
        """,
        pseudonymise=("staff_key",),
    ),
    # Finances (ADR 0008): amounts, dates and percentages; never expense names or notes.
    ExtractSpec(
        table="financial_reports",
        query="select id::text as report_id, year, month, period from financial_reports",
    ),
    ExtractSpec(
        table="daily_incomes",
        query="""
            select report_id::text as report_id, staff_id::text as staff_key, date as income_date, amount
            from daily_incomes
        """,
        pseudonymise=("staff_key",),
    ),
    ExtractSpec(
        table="report_expenses",
        query="select id::text as expense_id, report_id::text as report_id, amount from report_expenses",
    ),
    ExtractSpec(
        table="report_configs",
        query="""
            select report_id::text as report_id, savings_pct, reinvestment_pct, supplies_pct,
                   supplies_balance, supplies_deductions
            from report_configs
        """,
    ),
    ExtractSpec(
        table="reviews",
        query="""
            select id::text as review_id, staff_id::text as staff_key, booking_id::text as booking_id,
                   rating, is_visible, created_at
            from reviews
        """,
        pseudonymise=("staff_key",),
    ),
)

Fetcher = Callable[[ExtractSpec], list[dict[str, Any]]]


def pseudonymise(value: str | None, key: bytes) -> str | None:
    """Stable, non-reversible key for an ID: HMAC-SHA256 truncated to 80 bits (20 hex chars)."""
    if value is None:
        return None
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()[:20]


def extract(
    fetch: Fetcher, key: bytes, specs: tuple[ExtractSpec, ...] = SPECS
) -> Iterator[tuple[ExtractSpec, list[dict[str, Any]]]]:
    """Fetch every table and pseudonymise its identifying columns."""
    if len(key) < 16:
        raise ValueError("The pseudonymisation key must be at least 16 bytes")
    for spec in specs:
        rows = fetch(spec)
        for row in rows:
            for column in spec.pseudonymise:
                row[column] = pseudonymise(row[column], key)
        yield spec, rows


@contextmanager
def postgres_fetcher(conninfo: str) -> Iterator[Fetcher]:
    """A fetcher bound to one read-only connection, closed when the ``with`` block ends."""
    with psycopg.connect(conninfo, autocommit=False, row_factory=dict_row) as conn:
        conn.read_only = True

        def fetch(spec: ExtractSpec) -> list[dict[str, Any]]:
            with conn.cursor() as cur:
                cur.execute(spec.query)  # fixed queries from SPECS, no user input
                return list(cur.fetchall())

        yield fetch


def fixture_fetcher(path: Path) -> Fetcher:
    """Serve tables from a JSON fixture of synthetic data (offline runs, tests, demos)."""
    tables: Mapping[str, list[dict[str, Any]]] = json.loads(path.read_text(encoding="utf-8"))["tables"]

    def fetch(spec: ExtractSpec) -> list[dict[str, Any]]:
        return [dict(row) for row in tables.get(spec.table, [])]

    return fetch
