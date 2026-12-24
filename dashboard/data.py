"""Data access for the dashboard: read-only queries over the serving layer's Parquet files."""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

from lumen.brand import current_brand

BRAND = current_brand()
# Chart colours from the active brand (config/brand.toml, or LUMEN_BRAND_FILE): series from most to least
# prominent, the studio itself (`OWN`) and competitors (`OTHERS`).
SERIES = list(BRAND.dashboard.ramp)
OWN = BRAND.dashboard.own
OTHERS = BRAND.dashboard.others
FAMILY_ORDER = ["Pestañas", "Micropigmentación", "Cejas", "Depilación", "Adicionales"]
WEEKDAYS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
STATUS_ES = {
    "booked": "Con cita",
    "active": "Al día",
    "due": "Les toca retoque",
    "at_risk": "En riesgo",
    "lapsed": "No han vuelto",
    "add_ons_only": "Solo adicionales",
    "never_completed": "Sin citas completadas",
    "erased": "Datos borrados",
}
SEGMENT_ES = {
    "specialist": "Especialista",
    "likely_specialist": "Probable especialista",
    "beauty_generalist": "Belleza general",
    "hair_salon": "Peluquería",
    "other": "Otro",
}


BUNDLED_DEMO = Path(__file__).resolve().parent / "demo"


def serving_dir() -> Path:
    """LUMEN_DATA_DIR, else the project's data/; with neither exported, the synthetic demo bundled in git.

    The fallback is what the public demo (Streamlit Community Cloud) and a fresh clone show.
    """
    if "LUMEN_DATA_DIR" in os.environ:
        return Path(os.environ["LUMEN_DATA_DIR"]) / "serving"
    local = Path(__file__).resolve().parents[1] / "data" / "serving"
    return local if (local / "bookings.parquet").exists() else BUNDLED_DEMO / "serving"


@st.cache_data(ttl=600, show_spinner=False)
def table(name: str) -> pd.DataFrame:
    """One serving table as a DataFrame; empty if it has not been exported yet."""
    path = serving_dir() / f"{name}.parquet"
    if not path.exists():
        return pd.DataFrame()
    with duckdb.connect() as con:
        return con.execute("select * from read_parquet(?)", [str(path)]).df()


def money(value: float) -> str:
    return "$" + f"{round(value):,}".replace(",", ".")


def is_demo() -> bool:
    return serving_dir().parent.name == "demo"
