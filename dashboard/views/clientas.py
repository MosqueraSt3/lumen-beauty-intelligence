"""Where clients are in their refill cycle, retention per family and cross-selling opportunities."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from data import FAMILY_ORDER, SERIES, STATUS_ES, money, table

st.title("Clientas")
status = table("clients_by_status")
retention = table("retention_by_family")
cross = table("cross_sell")
satisfaction = table("satisfaction")
if status.empty:
    st.info("Aún no hay datos de clientas.")
    st.stop()

st.caption(
    "Cada clienta es una clave anónima: aquí se ven cantidades, no personas. "
    "Para contactarlas, búscalas en la app."
)
status["Estado"] = status["cycle_status"].map(STATUS_ES)
status["Familia"] = status["main_family_label_es"].fillna("Sin familia")

totals = status.groupby("cycle_status")["clients"].sum()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Al día", int(totals.get("active", 0) + totals.get("booked", 0)))
c2.metric("Les toca retoque", int(totals.get("due", 0)))
c3.metric("En riesgo", int(totals.get("at_risk", 0)))
c4.metric("No han vuelto", int(totals.get("lapsed", 0)))

st.subheader("Estado del ciclo por familia principal")
order = [STATUS_ES[s] for s in ("booked", "active", "due", "at_risk", "lapsed")]
fig = px.bar(
    status[status["cycle_status"].isin(["booked", "active", "due", "at_risk", "lapsed"])],
    x="clients",
    y="Estado",
    color="Familia",
    orientation="h",
    category_orders={"Estado": order, "Familia": FAMILY_ORDER},
    color_discrete_sequence=SERIES,
)
fig.update_layout(xaxis_title="Clientas", yaxis_title="", legend_title_text="", margin={"t": 10})
st.plotly_chart(fig, width="stretch")

due = status[status["cycle_status"] == "due"]
if not due.empty:
    st.success(
        f"**{int(due['clients'].sum())} clientas** están en su ventana de retoque sin cita. "
        f"En promedio cada una ha dejado {money((due['lifetime_revenue'].sum()) / due['clients'].sum())}."
    )

st.subheader("Ciclo supuesto vs. real")
with st.container():
    show = retention.rename(
        columns={
            "family_label_es": "Familia",
            "expected_cycle_days": "Supuesto (días)",
            "observed_median_cycle_days": "Real (días)",
            "observed_returns": "Retornos",
            "repeat_rate": "Vuelven",
            "clients": "Clientas",
        }
    )[["Familia", "Clientas", "Vuelven", "Supuesto (días)", "Real (días)", "Retornos"]]
    st.dataframe(
        show,
        hide_index=True,
        width="stretch",
        column_config={
            "Vuelven": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
            "Real (días)": st.column_config.NumberColumn(format="%.0f"),
        },
    )

st.subheader("Satisfacción")
if satisfaction.empty or satisfaction["responses"].sum() == 0:
    st.caption("Aún no hay respuestas de la encuesta que la app envía después de cada cita.")
else:
    answered = satisfaction[satisfaction["responses"] > 0]
    responses = int(answered["responses"].sum())
    s1, s2, s3 = st.columns(3)
    average = (answered["avg_rating"] * answered["responses"]).sum() / responses
    s1.metric("Calificación promedio", f"{average:.1f} de 5")
    s2.metric("Respuestas", responses)
    s3.metric("Respondió", f"{responses / satisfaction['completed_bookings'].sum():.0%}")
    st.dataframe(
        answered.rename(
            columns={
                "family_label_es": "Familia",
                "responses": "Respuestas",
                "response_rate": "Respondió",
                "avg_rating": "Promedio",
                "five_star_share": "5 estrellas",
                "low_rating_share": "3 o menos",
            }
        )[["Familia", "Respuestas", "Respondió", "Promedio", "5 estrellas", "3 o menos"]],
        hide_index=True,
        width="stretch",
        column_config={
            "Respondió": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
            "Promedio": st.column_config.NumberColumn(format="%.1f ★"),
            "5 estrellas": st.column_config.NumberColumn(format="percent"),
            "3 o menos": st.column_config.NumberColumn(format="percent"),
        },
    )
    st.caption("Lumen solo lee la calificación. Los comentarios se leen en la app de reservas.")

st.subheader("Venta cruzada")
with st.container():
    labels = retention.set_index("service_family")["family_label_es"].to_dict()
    cross["De"] = cross["base_family"].map(labels)
    cross["Nunca han usado"] = cross["other_family"].map(labels)
    heat = cross.pivot_table(index="De", columns="Nunca han usado", values="clients_without_other")
    fig2 = px.imshow(heat, text_auto=True, color_continuous_scale=[SERIES[4], SERIES[0]], aspect="auto")
    fig2.update_layout(margin={"t": 10}, coloraxis_showscale=False)
    st.plotly_chart(fig2, width="stretch")
    st.caption("Ejemplo: fila Pestañas, columna Cejas = clientas de pestañas que nunca se han hecho cejas.")
