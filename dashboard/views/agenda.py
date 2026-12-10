"""When clients come: completed bookings per weekday, filterable by family."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from data import FAMILY_ORDER, SERIES, WEEKDAYS, table

st.title("Agenda")
bookings = table("bookings")
if bookings.empty:
    st.info("Aún no hay datos de citas.")
    st.stop()

families = [f for f in FAMILY_ORDER if f in set(bookings["family_label_es"])]
with st.sidebar:
    st.subheader("Filtros")
    chosen = st.multiselect("Familias de servicio", families, default=families, key="agenda_families")

done = bookings[bookings["is_completed"] & bookings["family_label_es"].isin(chosen)].copy()
done["Día"] = done["iso_weekday"].map(lambda d: WEEKDAYS[int(d) - 1])
per_day = done.groupby(["Día", "family_label_es"], as_index=False).size()
fig = px.bar(
    per_day,
    x="Día",
    y="size",
    color="family_label_es",
    category_orders={"Día": WEEKDAYS, "family_label_es": FAMILY_ORDER},
    color_discrete_sequence=SERIES,
)
fig.update_layout(yaxis_title="Citas completadas", xaxis_title="", legend_title_text="", margin={"t": 10})
st.plotly_chart(fig, width="stretch")

logged_after = (bookings["lead_time_days"] < 0).mean()
st.info(
    f"El {logged_after:.0%} de las citas se registró después de ocurrida, así que las horas pueden "
    "no ser exactas. Por eso aquí se analizan días y no horas."
)
