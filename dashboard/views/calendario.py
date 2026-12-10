"""2027 campaign calendar: when to start each campaign, by service family, plus the demand hints behind it."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

from data import FAMILY_ORDER, SERIES, table
from lumen.reports.calendar_ics import Campaign, render_ics

st.title("Calendario de campañas")
calendar = table("campaign_calendar")
if calendar.empty:
    st.info("Aún no hay calendario de campañas.")
    st.stop()

for column in ("campaign_start", "campaign_end", "event_date"):
    calendar[column] = pd.to_datetime(calendar[column])

families = [f for f in FAMILY_ORDER if f in set(calendar["family_label_es"])]
with st.sidebar:
    st.subheader("Filtros")
    chosen = st.multiselect("Familias de servicio", families, default=families, key="calendar_families")
view = calendar[calendar["family_label_es"].isin(chosen)].sort_values("campaign_start")

today = pd.Timestamp(datetime.now(ZoneInfo("America/Bogota")).date())
upcoming = view[view["campaign_start"] >= today]
c1, c2, c3 = st.columns(3)
c1.metric("Campañas en 2027", len(view))
if not upcoming.empty:
    nxt = upcoming.iloc[0]
    c2.metric(
        "Próxima en iniciar",
        nxt["campaign_start"].strftime("%d/%m/%Y"),
        nxt["event_name_es"],
        delta_color="off",
    )
c3.metric("Fechas por confirmar", int((view["date_confidence"] == "approx").sum()))

st.subheader("Cuándo arrancar cada campaña")
timeline = view.assign(
    Fecha=view["event_name_es"] + view["date_confidence"].map({"approx": " *", "exact": ""}),
)
fig = px.timeline(
    timeline,
    x_start="campaign_start",
    x_end="event_date",
    y="Fecha",
    color="family_label_es",
    category_orders={"family_label_es": FAMILY_ORDER},
    color_discrete_sequence=SERIES,
    hover_data={"message_es": True, "campaign_start": "|%d/%m/%Y", "event_date": "|%d/%m/%Y"},
)
fig.update_yaxes(autorange="reversed", title="")
fig.update_layout(legend_title_text="", margin={"t": 10}, height=560)
st.plotly_chart(fig, width="stretch")
st.caption(
    "Cada barra va del inicio de la campaña a la fecha. Micropigmentación arranca 60 días antes para sanar "
    "y hacer el retoque a tiempo. * Fecha aproximada: confirmar antes de publicar."
)

campaigns = [
    Campaign(
        campaign_id=r.campaign_id,
        event_name=r.event_name_es,
        event_date=r.event_date.date(),
        family=r.family_label_es,
        start=r.campaign_start.date(),
        approx=r.date_confidence == "approx",
        message=r.message_es,
        uplift_2026=None if pd.isna(r.uplift_2026) else float(r.uplift_2026),
    )
    for r in view.itertuples()
]
st.download_button(
    "Descargar calendario (.ics) para Google Calendar",
    data=render_ics(campaigns).encode("utf-8"),
    file_name="campanas_2027.ics",
    mime="text/calendar",
    icon=":material/calendar_add_on:",
)

st.subheader("Detalle")
st.dataframe(
    view.rename(
        columns={
            "campaign_start": "Iniciar",
            "event_date": "Fecha",
            "event_name_es": "Ocasión",
            "family_label_es": "Servicio",
            "message_es": "Idea",
        }
    )[["Iniciar", "Fecha", "Ocasión", "Servicio", "Idea"]],
    hide_index=True,
    width="stretch",
    column_config={
        "Iniciar": st.column_config.DateColumn(format="DD/MM/YYYY"),
        "Fecha": st.column_config.DateColumn(format="DD/MM/YYYY"),
    },
)

left, right = st.columns(2)
with left:
    st.subheader("Demanda según la parte del mes")
    parts = table("month_part_effect")
    if not parts.empty:
        parts = parts.sort_values("month_part")
        parts["Días del mes"] = parts["month_part"].str.replace("-", " al ")
        fig2 = px.bar(parts, x="Días del mes", y="index_vs_average", color_discrete_sequence=[SERIES[0]])
        fig2.add_hline(y=1, line_dash="dot", line_color=SERIES[2])
        fig2.update_layout(yaxis_title="Citas por día vs. promedio", xaxis_title="", margin={"t": 10})
        st.plotly_chart(fig2, width="stretch")
        st.caption("Días abiertos (sin domingos ni festivos). 1 = día promedio.")
with right:
    st.subheader("Qué pasó en 2026")
    uplift = table("event_uplift")
    if not uplift.empty:
        st.dataframe(
            uplift.sort_values("event_date").rename(
                columns={
                    "event_name_es": "Ocasión",
                    "completed_bookings": "Citas 2 semanas antes",
                    "uplift": "vs. lo normal",
                }
            )[["Ocasión", "Citas 2 semanas antes", "vs. lo normal"]],
            hide_index=True,
            width="stretch",
            column_config={"vs. lo normal": st.column_config.NumberColumn(format="%.2fx")},
        )
        st.caption("Con pocos meses de datos son indicios, no certezas: se afinan cada año.")
