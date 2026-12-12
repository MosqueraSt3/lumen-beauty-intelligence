"""Smoke tests: every dashboard page renders without exceptions on the synthetic demo data.

Needs the `dashboard` dependency group and the demo serving layer (`make demo`); skipped otherwise.
`make check` runs them after building the demo data.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = ROOT / "data" / "demo"
APP = ROOT / "dashboard" / "app.py"

pytestmark = pytest.mark.skipif(
    not (DEMO_DIR / "serving" / "bookings.parquet").exists(),
    reason="demo serving layer missing; run `make demo` first",
)


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("LUMEN_DATA_DIR", str(DEMO_DIR))
    monkeypatch.chdir(APP.parent)
    monkeypatch.syspath_prepend(str(APP.parent))
    return AppTest.from_file(str(APP), default_timeout=30)


@pytest.mark.parametrize(
    ("page", "title"),
    [
        ("views/resumen.py", "Resumen"),
        ("views/clientas.py", "Clientas"),
        ("views/rentabilidad.py", "Rentabilidad"),
        ("views/competencia.py", "Competencia"),
        ("views/agenda.py", "Agenda"),
        ("views/calendario.py", "Calendario de campañas"),
    ],
)
def test_page_renders(app: AppTest, page: str, title: str) -> None:
    app.run()
    app.switch_page(page).run()

    assert not app.exception, [e.value for e in app.exception]
    assert app.title[0].value == title
    assert any("demostración" in w.value for w in app.sidebar.warning), "demo data must be labelled"


def test_family_filter_changes_the_numbers(app: AppTest) -> None:
    app.run()
    app.switch_page("views/resumen.py").run()
    everything = app.metric[1].value

    app.multiselect[0].set_value(["Cejas"]).run()

    assert not app.exception
    assert app.metric[1].value != everything


def test_serving_dir_falls_back_to_the_bundled_demo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.syspath_prepend(str(APP.parent))
    import data

    monkeypatch.setenv("LUMEN_DATA_DIR", str(tmp_path))
    assert data.serving_dir() == tmp_path / "serving"

    monkeypatch.delenv("LUMEN_DATA_DIR")
    expected = ROOT / "data" / "serving"
    if not (expected / "bookings.parquet").exists():
        expected = data.BUNDLED_DEMO / "serving"
    assert data.serving_dir() == expected
    assert (data.BUNDLED_DEMO / "serving" / "bookings.parquet").exists()
