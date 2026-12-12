"""What each service leaves per hour, and how the supplies fund behaves each fortnight (ADR 0008)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from data import FAMILY_ORDER, OWN, SERIES, money, table

st.title("Rentabilidad")
services = table("service_profitability")
fortnights = table("finance_by_fortnight")
if services.empty or fortnights.empty:
    st.info("Aún no hay quincenas con ingresos registrados en Finanzas.")
    st.stop()

st.caption(
    "Lo que le queda al estudio de cada servicio después de la comisión, los insumos (lo que cada quincena "
    "aparta para reabastecer, repartido según lo cobrado) y los gastos fijos (repartidos por horas de cita). "
    "Las horas son la duración de cada servicio en la app."
)

revenue = services["revenue"].sum()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Ingresos por citas", money(revenue))
c2.metric("Comisiones", f"{services['commission'].sum() / revenue:.0%}")
c3.metric("Insumos", f"{services['supplies_cost'].sum() / revenue:.0%}")
c4.metric("Le queda al estudio", f"{services['margin'].sum() / revenue:.0%}")

st.subheader("Lo que deja cada hora de trabajo, por servicio")
ranked = services.sort_values("margin_per_hour")
fig = px.bar(
    ranked,
    x="margin_per_hour",
    y="service_name",
    color="family_label_es",
    orientation="h",
    category_orders={"family_label_es": FAMILY_ORDER},
    color_discrete_sequence=SERIES,
    hover_data={"bookings": True, "margin_per_booking": ":,.0f", "margin_per_hour": ":,.0f"},
)
fig.update_layout(
    xaxis_title="Pesos por hora", yaxis_title="", legend_title_text="", margin={"t": 10}, height=420
)
st.plotly_chart(fig, width="stretch")
losing = services[services["margin"] < 0]
if not losing.empty:
    st.warning(
        f"{len(losing)} servicios no cubren su parte de los gastos fijos con la duración que tienen "
        "en la app: "
        + ", ".join(losing.sort_values("margin")["service_name"])
        + ". Si en la práctica duran menos, corrijan la duración en Servicios y el número cambia."
    )

with st.container():
    show = services.sort_values("margin_per_hour", ascending=False).rename(
        columns={
            "service_name": "Servicio",
            "family_label_es": "Familia",
            "bookings": "Citas",
            "revenue": "Ingresos",
            "margin_per_booking": "Deja por cita",
            "margin_per_hour": "Deja por hora",
            "margin_rate": "Margen",
        }
    )[["Servicio", "Familia", "Citas", "Ingresos", "Deja por cita", "Deja por hora", "Margen"]]
    st.dataframe(
        show,
        hide_index=True,
        width="stretch",
        column_config={
            "Ingresos": st.column_config.NumberColumn(format="$%,.0f"),
            "Deja por cita": st.column_config.NumberColumn(format="$%,.0f"),
            "Deja por hora": st.column_config.NumberColumn(format="$%,.0f"),
            "Margen": st.column_config.NumberColumn(format="percent"),
        },
    )

st.subheader("Fondo de insumos por quincena")
fortnights["Quincena"] = (
    fortnights["fortnight_month"].astype(str).str.zfill(2) + "/" + fortnights["fortnight"].astype(str) + "ª"
)
fortnights = fortnights.sort_values(["fortnight_year", "fortnight_month", "fortnight"])
fig2 = px.bar(fortnights, x="Quincena", y="supplies_allocation", color_discrete_sequence=[OWN])
fig2.update_layout(xaxis_title="", yaxis_title="Apartado para insumos", margin={"t": 10})
st.plotly_chart(fig2, width="stretch")
share = fortnights["supplies_allocation"].sum() / fortnights["registered_income"].sum()
low, high = fortnights["supplies_share_of_income"].min(), fortnights["supplies_share_of_income"].max()
st.caption(
    f"En total se apartó el {share:.1%} de los ingresos, pero por quincena varió entre {low:.1%} "
    f"y {high:.1%}: "
    "el porcentaje se aplica a lo que queda después de comisiones y gastos fijos, así que una quincena floja "
    "aparta muy poco aunque se hayan hecho servicios que gastan insumos."
)
gap = pd.DataFrame(
    {
        "Quincena": fortnights["Quincena"],
        "Registrado en Finanzas": fortnights["registered_income"],
        "Según las citas": fortnights["booked_revenue"],
    }
)
gap["Diferencia"] = gap["Registrado en Finanzas"] - gap["Según las citas"]
with st.expander("¿Cuadran Finanzas y las citas?"):
    st.dataframe(
        gap,
        hide_index=True,
        width="stretch",
        column_config={c: st.column_config.NumberColumn(format="$%,.0f") for c in gap.columns[1:]},
    )
    st.caption("Una diferencia grande suele ser una cita sin registrar en la app o un ingreso sin cita.")
