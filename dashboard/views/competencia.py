"""Live competitor analysis (ADR 0006): Google Places content is queried on demand and kept only in this
session's memory. Nothing about competitors is read from or written to disk, except place IDs."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from data import OTHERS, OWN, SEGMENT_ES, SERIES, is_demo, table
from lumen.competition import CompetitionError, run_competition
from lumen.config import get_settings
from lumen.sources import google_static_map

st.title("Competencia")
offline = is_demo()
st.caption(
    "Los datos de Google Maps se consultan en el momento y no se guardan: solo viven mientras esta página "
    "está abierta. Cada consulta usa hasta 200 llamadas de la API de Google."
    if not offline
    else "Datos de demostración: negocios ficticios, sin llamadas a Google."
)

if st.button("Consultar competencia ahora", type="primary", icon=":material/travel_explore:"):
    with st.spinner("Consultando Google Maps y calculando… (1 a 2 minutos)"):
        try:
            run = run_competition(get_settings(), offline=offline)
        except CompetitionError as exc:
            st.error(f"No se pudo completar la consulta; no se guardó nada. {exc}")
            st.stop()
        map_png = None
        settings = get_settings()
        if not offline and settings.google_maps_api_key is not None:
            studio = run.report.studio
            try:
                map_png = google_static_map.fetch_png(
                    google_static_map.build_params(
                        (studio.latitude, studio.longitude) if studio else None,
                        [(c.latitude, c.longitude) for c in run.report.competitors],
                    ),
                    settings.google_maps_api_key.get_secret_value(),
                )
            except Exception as exc:
                st.warning(f"Mapa no disponible: {exc}")
        st.session_state["competition"] = {"run": run, "map_png": map_png}

state = st.session_state.get("competition")
if state is None:
    st.info("Pulsa **Consultar competencia ahora** para ver el mapa, el ranking y el tamaño del mercado.")
    st.stop()

run = state["run"]
direct = pd.DataFrame(run.direct)
places = pd.DataFrame(run.competitors)
studio = direct[direct["is_own_studio"]]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Negocios de belleza", int((places["is_operational"] & ~places["is_own_studio"]).sum()))
c2.metric("Competidores directos", int((~direct["is_own_studio"]).sum()))
if not studio.empty:
    c3.metric("Su puesto", f"{int(studio['weighted_rank'].iloc[0])} de {len(direct)}")
    c4.metric("Sus reseñas", int(studio["review_count"].iloc[0]))
calls = "consultas simuladas" if offline else "llamadas a Google"
st.caption(f"Consultado {run.fetched_at:%d/%m/%Y %H:%M} UTC · {run.requests_used} {calls}.")

st.subheader("Mapa")
if state["map_png"]:
    st.image(
        state["map_png"], caption="Mapa de Google. E = su estudio; puntos naranja = competidores directos."
    )
elif offline:
    fig = px.scatter(
        direct,
        x="longitude",
        y="latitude",
        color=direct["is_own_studio"].map({True: "Su estudio", False: "Competidor directo"}),
        hover_name="place_name",
        color_discrete_map={"Su estudio": OWN, "Competidor directo": OTHERS},
    )
    fig.update_layout(xaxis_visible=False, yaxis_visible=False, legend_title_text="", margin={"t": 10})
    st.plotly_chart(fig, width="stretch")
    st.caption("Demostración: posiciones ficticias sin mapa de fondo.")
else:
    st.info("Activa la **Maps Static API** en Google Cloud y agrégala a la clave para ver el mapa.")

st.subheader("Ranking de competidores directos")
ranking = direct.assign(Tipo=direct["segment"].map(SEGMENT_ES)).rename(
    columns={
        "weighted_rank": "#",
        "place_name": "Negocio",
        "rating": "Estrellas",
        "review_count": "Reseñas",
        "weighted_rating": "Ponderada",
        "distance_km_to_studio": "Km al estudio",
        "google_maps_url": "Maps",
    }
)[["#", "Negocio", "Tipo", "Estrellas", "Reseñas", "Ponderada", "Km al estudio", "Maps"]]
st.dataframe(
    ranking,
    hide_index=True,
    width="stretch",
    column_config={"Maps": st.column_config.LinkColumn(display_text="Abrir")},
)
st.caption("Datos de Google Maps.")

market = table("market_size")
current = market.dropna(subset=["clients_served"]) if not market.empty else market
if not current.empty:
    st.subheader("Tamaño del mercado")
    core = int(current["core_women"].iloc[0])
    studios = int((~direct["is_own_studio"]).sum()) + 1
    m1, m2, m3 = st.columns(3)
    m1.metric(
        f"Mujeres de 15 a 64 en Ibagué urbana ({int(current['year'].iloc[0])})", f"{core:,}".replace(",", ".")
    )
    m2.metric("Mujeres por estudio especialista", f"{round(core / studios):,}".replace(",", "."))
    m3.metric("Clientas atendidas sobre ese mercado", f"{current['share_of_core_market'].iloc[0]:.3%}")
    groups = current[current["age_group"] != "0-14"].sort_values("age_group")
    fig3 = px.bar(groups, x="age_group", y="women", color_discrete_sequence=[SERIES[0]])
    fig3.update_layout(xaxis_title="Edad", yaxis_title="Mujeres", margin={"t": 10})
    st.plotly_chart(fig3, width="stretch")
    st.caption(
        "Fuente: DANE, proyecciones de población municipal (base CNPV 2018, actualización post-COVID)."
    )
