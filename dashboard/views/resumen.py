"""Revenue and activity over time, filterable by period and service family."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from data import FAMILY_ORDER, SERIES, money, table

st.title("Resumen")
bookings = table("bookings")
if bookings.empty:
    st.info("Aún no hay datos de citas.")
    st.stop()

bookings["booked_month"] = pd.to_datetime(bookings["booked_month"])
months = sorted(bookings["booked_month"].dt.to_period("M").unique())
# Start from the first month with real activity; earlier months only hold test bookings.
per_month = bookings[bookings["is_completed"]].groupby(bookings["booked_month"].dt.to_period("M")).size()
first_active = next((m for m in months if per_month.get(m, 0) >= 10), months[0])
families = [f for f in FAMILY_ORDER if f in set(bookings["family_label_es"])]

with st.sidebar:
    st.subheader("Filtros")
    start, end = st.select_slider(
        "Periodo",
        options=months,
        value=(first_active, months[-1]),
        format_func=lambda p: p.strftime("%b %Y"),
    )
    chosen = st.multiselect("Familias de servicio", families, default=families)

period = bookings["booked_month"].dt.to_period("M")
view = bookings[(period >= start) & (period <= end) & bookings["family_label_es"].isin(chosen)]
done = view[view["is_completed"]]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Ingresos", money(view["revenue"].sum()))
c2.metric("Citas completadas", f"{len(done)}")
c3.metric("Ticket promedio", money(done["price_charged"].mean()) if len(done) else "—")
cancel_rate = (view["status"].isin(["cancelled", "no_show"])).mean() if len(view) else 0
c4.metric("Canceladas o no asistió", f"{cancel_rate:.0%}")

monthly = (
    view.groupby([view["booked_month"].dt.strftime("%Y-%m"), "family_label_es"], as_index=False)["revenue"]
    .sum()
    .rename(columns={"booked_month": "Mes", "family_label_es": "Familia", "revenue": "Ingresos"})
)
fig = px.bar(
    monthly,
    x="Mes",
    y="Ingresos",
    color="Familia",
    category_orders={"Familia": FAMILY_ORDER},
    color_discrete_sequence=SERIES,
)
fig.update_layout(legend_title_text="", margin={"t": 10}, yaxis_tickprefix="$", yaxis_tickformat=",.0f")
st.subheader("Ingresos por mes")
st.plotly_chart(fig, width="stretch")

left, right = st.columns(2)
by_family = (
    done.groupby("family_label_es", as_index=False)
    .agg(Ingresos=("revenue", "sum"), Citas=("booking_id", "count"), Ticket=("price_charged", "mean"))
    .rename(columns={"family_label_es": "Familia"})
    .sort_values("Ingresos", ascending=False)
)
with left:
    st.subheader("Por familia")
    st.dataframe(
        by_family,
        hide_index=True,
        column_config={
            "Ingresos": st.column_config.NumberColumn(format="dollar"),
            "Ticket": st.column_config.NumberColumn(format="dollar"),
        },
        width="stretch",
    )
with right:
    st.subheader("Servicios que más ingresan")
    top = (
        done.groupby("service_name", as_index=False)["revenue"]
        .sum()
        .nlargest(8, "revenue")
        .sort_values("revenue")
    )
    fig2 = px.bar(top, x="revenue", y="service_name", orientation="h", color_discrete_sequence=[SERIES[0]])
    fig2.update_layout(xaxis_title="", yaxis_title="", margin={"t": 10}, xaxis_tickprefix="$")
    st.plotly_chart(fig2, width="stretch")
