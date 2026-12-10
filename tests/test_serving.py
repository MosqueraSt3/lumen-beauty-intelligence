from pathlib import Path

import duckdb

from lumen.serving import EXPORTS, export_serving


def test_exports_drop_client_and_staff_keys(tmp_path: Path) -> None:
    warehouse = tmp_path / "w.duckdb"
    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema marts")
        con.execute(
            "create table marts.fct_bookings as "
            "select 'b1' as booking_id, 'k1' as client_key, 's1' as staff_key, 90000 as revenue"
        )

    counts = export_serving(warehouse, tmp_path / "serving")

    assert counts == {"bookings": 1}, "only marts that exist are exported"
    parquet = str(tmp_path / "serving" / "bookings.parquet")
    with duckdb.connect() as con:
        columns = [r[0] for r in con.execute("describe select * from read_parquet(?)", [parquet]).fetchall()]
    assert columns == ["booking_id", "revenue"]


def test_every_export_reads_a_mart() -> None:
    assert all(e.relation.startswith("marts.") for e in EXPORTS)
    assert len({e.name for e in EXPORTS}) == len(EXPORTS)
