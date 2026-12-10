from datetime import date
from pathlib import Path

import duckdb
import pytest

from lumen.reports.competition import (
    build_insights,
    load_report_data,
    render_html,
    reviews_to_reach,
    write_report_file,
)


def test_reviews_to_reach_solves_the_bayesian_average() -> None:
    # (n*5 + 10*4.8) / (n + 10) > 4.9  <=>  n > 10
    assert reviews_to_reach(4.9, rating=5.0, reviews=4, prior_mean=4.8, prior_reviews=10) == 7
    assert reviews_to_reach(4.9, rating=5.0, reviews=50, prior_mean=4.8, prior_reviews=10) == 0
    assert reviews_to_reach(4.9, rating=4.8, reviews=4, prior_mean=4.8, prior_reviews=10) is None


@pytest.fixture
def warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "w.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create schema marts")
        con.execute(
            """
            create table marts.mart_direct_competition as
            select * from (values
              ('a', 'Estudio A', 'specialist', false, 5.0, 120, 4.97, 1, true, 4.4, -75.2, 'https://m', 3.1),
              ('b', 'Estudio <B>', 'likely_specialist', false, 5.0, 30, 4.93, 2, true, 4.4, -75.2, null, 1.4),
              ('own', 'El Estudio', 'likely_specialist', true, 5.0, 12, 4.91, 3, false, 4.4, -75.2, null, 0),
              ('c', 'Estudio C', 'specialist', false, 4.5, 3, 4.75, 4, false, 4.4, -75.2, null, 0.8)
            ) as t(place_id, place_name, segment, is_own_studio, rating, review_count, weighted_rating,
                   weighted_rank, has_website, latitude, longitude, google_maps_url, distance_km_to_studio)
            """
        )
        con.execute(
            """
            create table marts.dim_competitors as
            select * from (values
              ('a', 'Estudio A', true, false, true, 5.0, 120, 4.44, -75.20, date '2026-12-09', 4.8, 10),
              ('b', 'Estudio <B>', true, false, true, 5.0, 30, 4.43, -75.21, date '2026-12-09', 4.8, 10),
              ('own', 'El Estudio', true, true, true, 5.0, 12, 4.42, -75.22, date '2026-12-09', 4.8, 10),
              ('c', 'Estudio C', true, false, true, 4.5, 3, 4.41, -75.23, date '2026-12-09', 4.8, 10),
              ('x', 'Peluquería X', true, false, false, 4.0, 9, 4.40, -75.24, date '2026-12-09', 4.8, 10)
            ) as t(place_id, place_name, is_operational, is_own_studio, is_direct_competitor, rating,
                   review_count, latitude, longitude, last_seen_on, market_avg_rating, rating_prior_reviews)
            """
        )
        con.execute("alter table marts.dim_competitors add column segment varchar default 'specialist'")
    return path


def test_report_data_and_insights(warehouse: Path) -> None:
    data = load_report_data(warehouse)

    assert data.census_date == date(2026, 12, 9)
    assert data.businesses == 4  # operational, excluding the studio itself
    assert data.studio is not None
    assert data.studio.weighted_rank == 3
    titles = [title for title, _ in build_insights(data)]
    assert "Las reseñas son el camino más corto al podio" not in titles  # already in the top 3
    assert "Agreguen su página web al perfil de Google" in titles
    assert any("Estudio A (120)" in body for _, body in build_insights(data))


def test_report_is_written_and_escapes_names(warehouse: Path, tmp_path: Path) -> None:
    path = write_report_file(load_report_data(warehouse), tmp_path / "r.html")

    page = path.read_text(encoding="utf-8")
    assert "Datos de Google Maps" in page
    assert "openstreetmap" not in page.lower(), "Places content may only be mapped on a Google map"
    assert "diciembre de 2026" in page
    assert "Estudio &lt;B&gt;" in page
    assert "Estudio <B>" not in page.split("<script>")[0]


def test_empty_warehouse_is_reported_clearly(tmp_path: Path) -> None:
    path = tmp_path / "empty.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create schema marts")
        con.execute(
            "create table marts.mart_direct_competition (place_id varchar, place_name varchar,"
            " segment varchar, is_own_studio boolean, rating double, review_count int,"
            " weighted_rating double,"
            " weighted_rank int, has_website boolean, latitude double, longitude double,"
            " google_maps_url varchar, distance_km_to_studio double)"
        )
        con.execute(
            "create table marts.dim_competitors (place_id varchar, place_name varchar, segment varchar,"
            " is_operational boolean, is_own_studio boolean, is_direct_competitor boolean, rating double,"
            " review_count int, latitude double, longitude double, last_seen_on date,"
            " market_avg_rating double, rating_prior_reviews int)"
        )
    with pytest.raises(ValueError, match="no census"):
        load_report_data(path)


def test_report_embeds_the_google_static_map(warehouse: Path) -> None:
    page = render_html(load_report_data(warehouse), map_png=b"\x89PNG fake")
    assert 'src="data:image/png;base64,' in page
