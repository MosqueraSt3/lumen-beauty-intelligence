"""Lumen dashboard. Run with `make dashboard` (real data) or `make dashboard-demo` (synthetic data)."""

from __future__ import annotations

import streamlit as st

from data import BRAND, is_demo, serving_dir, table

st.set_page_config(page_title="Lumen", page_icon=BRAND.page_icon, layout="wide")
if BRAND.logo is not None:
    st.logo(str(BRAND.logo), link=BRAND.link or None)

if table("bookings").empty:
    st.error(
        f"No hay datos en {serving_dir()}. Ejecuta `make pipeline` (datos reales) "
        "o `make demo` (datos de prueba)."
    )
    st.stop()

if is_demo():
    st.sidebar.warning("Datos de **demostración**: clientas, citas y negocios son ficticios.")

pages = st.navigation(
    [
        st.Page("views/resumen.py", title="Resumen", icon=":material/insights:", default=True),
        st.Page("views/clientas.py", title="Clientas", icon=":material/favorite:"),
        st.Page("views/rentabilidad.py", title="Rentabilidad", icon=":material/payments:"),
        st.Page("views/competencia.py", title="Competencia", icon=":material/storefront:"),
        st.Page("views/agenda.py", title="Agenda", icon=":material/calendar_month:"),
        st.Page("views/calendario.py", title="Calendario", icon=":material/campaign:"),
    ]
)
st.sidebar.caption(f"[{BRAND.byline}]({BRAND.link})" if BRAND.link else BRAND.byline)
pages.run()
