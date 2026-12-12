"""Booking app extraction: pseudonymisation, column allowlist and the offline pipeline."""

import json
import re
from pathlib import Path
from typing import Any

import duckdb
import pytest
from typer.testing import CliRunner

from lumen.cli import BOOKINGS_FIXTURE, app
from lumen.reports.clients import build_insights, load_clients_data
from lumen.sources.bookings_db import SPECS, ExtractSpec, extract, fixture_fetcher, pseudonymise

KEY = b"test-key-with-enough-bytes"
PERSONAL_COLUMNS = {
    "email",
    "full_name",
    "phone",
    "birth_date",
    "password_hash",
    "avatar_url",
    "favorite_color",
    "notes",
    "cancellation_reason",
    "comment",
    "content",
    "block_reason",
}


def test_pseudonymise_is_stable_keyed_and_short() -> None:
    a = pseudonymise("8f0d6c2e-1111-4a5b-9c3d-000000000001", KEY)
    assert a == pseudonymise("8f0d6c2e-1111-4a5b-9c3d-000000000001", KEY)
    assert a != pseudonymise("8f0d6c2e-1111-4a5b-9c3d-000000000001", b"another-key-of-16-bytes")
    assert a is not None
    assert re.fullmatch(r"[0-9a-f]{20}", a)
    assert pseudonymise(None, KEY) is None


def test_short_keys_are_rejected() -> None:
    with pytest.raises(ValueError, match="16 bytes"):
        list(extract(lambda spec: [], b"short"))


def test_queries_never_select_personal_columns() -> None:
    for spec in SPECS:
        query = spec.query.lower()
        assert "select *" not in query, spec.table
        for column in PERSONAL_COLUMNS:
            assert not re.search(rf"\b{column}\b", query), f"{spec.table} selects {column}"


def test_identifying_columns_are_replaced_before_storage() -> None:
    raw_id = "8f0d6c2e-1111-4a5b-9c3d-000000000001"
    spec = ExtractSpec(table="bookings", query="select 1", pseudonymise=("client_key", "staff_key"))

    def fetch(_: ExtractSpec) -> list[dict[str, Any]]:
        return [{"client_key": raw_id, "staff_key": raw_id, "booking_id": "b1"}]

    [(_, rows)] = list(extract(fetch, KEY, (spec,)))
    assert rows[0]["client_key"] == pseudonymise(raw_id, KEY)
    assert rows[0]["booking_id"] == "b1"
    assert raw_id not in json.dumps(rows)


def test_fixture_covers_every_extracted_table() -> None:
    fetch = fixture_fetcher(BOOKINGS_FIXTURE)
    tables = {spec.table: fetch(spec) for spec in SPECS}
    assert tables["bookings"]
    assert tables["services"]
    assert set(tables) == {spec.table for spec in SPECS}


def test_offline_extract_writes_pseudonymised_snapshots(
    isolated_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A fixture with one empty table, to check it still loads as an empty snapshot
    doc = json.loads(BOOKINGS_FIXTURE.read_text(encoding="utf-8"))
    doc["tables"]["reviews"] = []
    fixture = tmp_path / "bookings.json"
    fixture.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr("lumen.cli.BOOKINGS_FIXTURE", fixture)
    runner = CliRunner()
    result = runner.invoke(app, ["bookings", "extract", "--offline"])
    assert result.exit_code == 0, result.output

    files = sorted((isolated_settings / "raw" / "bookings_db").rglob("*.jsonl"))
    assert {f.parts[-3] for f in files} == {spec.table for spec in SPECS}
    original_ids = {
        row["client_key"]
        for row in json.loads(BOOKINGS_FIXTURE.read_text(encoding="utf-8"))["tables"]["clients"]
    }
    stored = "".join(f.read_text(encoding="utf-8") for f in files)
    assert not any(original in stored for original in original_ids)

    load = runner.invoke(app, ["warehouse", "load"])
    assert load.exit_code == 0, load.output
    with duckdb.connect(str(isolated_settings / "warehouse" / "lumen.duckdb"), read_only=True) as con:
        row = con.execute("select count(*) from raw.bookings_db__reviews").fetchone()
    assert row == (0,), "an empty table is still loaded as an empty snapshot"


def test_bookings_extract_without_secrets_fails_clearly(isolated_settings: Path) -> None:
    result = CliRunner().invoke(app, ["bookings", "extract"])
    assert result.exit_code == 2
    assert "LUMEN_PSEUDONYM_KEY" in result.output


@pytest.fixture
def clients_warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "w.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create schema marts")
        con.execute(
            """
            create table marts.dim_clients as select * from (values
              ('a', 3, true, 300000.0, 'due', date '2026-12-05'),
              ('b', 1, false, 90000.0, 'active', date '2026-12-05'),
              ('c', 2, true, 180000.0, 'lapsed', date '2026-12-05')
            ) t(client_key, completed_visits, is_returning, lifetime_revenue, cycle_status, as_of_date)
            """
        )
        con.execute(
            """
            create table marts.agg_monthly_revenue as select * from (values
              (date '2026-06-01', 'lashes', 'Pestañas', 1000000, 12, 10, 10, 80000.0),
              (date '2026-07-01', 'lashes', 'Pestañas', 1100000, 13, 11, 3, 80000.0),
              (date '2026-08-01', 'lashes', 'Pestañas', 1200000, 14, 12, 2, 80000.0),
              (date '2026-09-01', 'lashes', 'Pestañas', 1300000, 15, 12, 2, 80000.0),
              (date '2026-10-01', 'lashes', 'Pestañas', 1400000, 16, 13, 2, 80000.0),
              (date '2026-11-01', 'lashes', 'Pestañas', 1500000, 17, 14, 2, 80000.0),
              (date '2026-12-01', 'lashes', 'Pestañas', 200000, 2, 2, 0, 80000.0)
            ) t(booked_month, service_family, family_label_es, revenue, completed_bookings, clients,
                new_clients, avg_ticket)
            """
        )
        con.execute(
            """
            create table marts.agg_retention_by_family as select * from (values
              ('lashes', 'Pestañas', 21, null, 40, 16.0, 14.0, 18.0, 16, true, 20, 0.7),
              ('brows', 'Cejas', 30, null, 3, 40.0, 35.0, 45.0, 30, false, 10, 0.2)
            ) t(service_family, family_label_es, expected_cycle_days, first_visit_cycle_days,
                observed_returns, observed_median_cycle_days, observed_p25_cycle_days,
                observed_p75_cycle_days, cycle_days_used, is_cycle_observed, clients, repeat_rate)
            """
        )
        con.execute(
            """
            create table marts.agg_cross_sell as select * from (values
              ('lashes', 'brows', 20, 4, 16)
            ) t(base_family, other_family, base_clients, clients_with_other, clients_without_other)
            """
        )
        con.execute(
            """
            create table marts.agg_satisfaction_by_family as select * from (values
              ('lashes', 'Pestañas', 40, 16, 0.4, 4.6, 0.7, 0.05, date '2026-09-01'),
              ('micropigmentation', 'Micropigmentación', 10, 4, 0.4, 3.5, 0.25, 0.5, date '2026-09-01')
            ) t(service_family, family_label_es, completed_bookings, responses, response_rate, avg_rating,
                five_star_share, low_rating_share, surveys_from)
            """
        )
        con.execute(
            """
            create table marts.agg_service_profitability as select * from (values
              ('s1', 'Micro de cejas', 'Micropigmentación', 20, 2000000.0, 400000.0, 60.0, 20000.0, 6667.0),
              ('s2', 'Volumen', 'Pestañas', 30, 1500000.0, 150000.0, 60.0, 5000.0, 2500.0),
              ('s3', 'Depilación de bozo', 'Depilación', 12, 60000.0, -40000.0, 12.0, -3300.0, -3300.0)
            ) t(service_id, service_name, family_label_es, bookings, revenue, margin, hours,
                margin_per_booking, margin_per_hour)
            """
        )
        con.execute("alter table marts.agg_service_profitability add column margin_rate double default 0.1")
        con.execute(
            """
            create table marts.agg_finance_by_fortnight as select * from (values
              (2026, 9, 1, 1000000.0, 80000.0, 0.08), (2026, 9, 2, 1000000.0, 20000.0, 0.02),
              (2026, 10, 1, 1000000.0, 60000.0, 0.06), (2026, 10, 2, 1000000.0, 40000.0, 0.04)
            ) t(fortnight_year, fortnight_month, fortnight, registered_income, supplies_allocation,
                supplies_share_of_income)
            """
        )
        con.execute(
            """
            create table marts.fct_bookings as select * from (values
              (1, true, -1), (2, true, 2), (3, true, 0), (4, true, 1), (5, true, 3), (6, true, 0)
            ) t(iso_weekday, is_completed, lead_time_days)
            """
        )
    return path


def test_clients_insights_follow_the_data(clients_warehouse: Path) -> None:
    data = load_clients_data(clients_warehouse)
    titles = [title for title, _ in build_insights(data)]

    assert "1 clientas ya deberían haber vuelto" in titles
    assert "Sus clientas de pestañas vuelven cada 16 días" in titles
    assert any(t.startswith("16 de 20 clientas de pestañas") for t in titles)
    assert any(t.startswith("Solo el 20 %") for t in titles)
    assert any(t.startswith("Ingresos al alza") for t in titles)
    insights = dict(build_insights(data))
    satisfaction = insights["Sus clientas les ponen 4.4 de 5"]
    assert "Respondió el 40 %" in satisfaction
    assert "micropigmentación (3.5)" in satisfaction
    assert insights["Una hora de Micro de cejas deja $6.667"].endswith("prioricen los primeros.")
    assert "Depilación de bozo" in insights["1 servicios no cubren su parte de los gastos fijos"]
    assert (
        "entre 2.0% y 8.0%" in insights["El fondo de insumos fue el 5.0% de los ingresos, pero muy irregular"]
    )
