"""Clients and sales report (Spanish, self-contained HTML) built from the booking marts.

Clients appear only as counts: the warehouse holds pseudonymised keys, never names or contacts.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from lumen.reports.layout import horizontal_bars, money, money_short, page, stacked_bars

MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MONTHS_LONG_ES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
WEEKDAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
STATUS_ES = {
    "booked": "Con cita agendada",
    "active": "Al día",
    "due": "Les toca retoque",
    "at_risk": "En riesgo",
    "lapsed": "No han vuelto",
}
FAMILY_ORDER = ("lashes", "micropigmentation", "brows", "waxing", "add_ons")
# Below this many survey answers the average says little, so the report does not comment on it.
MIN_SURVEY_RESPONSES = 10
# Services with fewer completed bookings in the finance period are too noisy to rank.
MIN_BOOKINGS_FOR_PROFITABILITY = 10


@dataclass(frozen=True, slots=True)
class ClientsData:
    as_of: date
    monthly: list[dict[str, Any]]
    statuses: dict[str, dict[str, float]]
    families: list[dict[str, Any]]
    cross_sell: list[dict[str, Any]]
    satisfaction: list[dict[str, Any]]
    profitability: list[dict[str, Any]]
    fortnights: list[dict[str, Any]]
    weekdays: dict[int, int]
    served_clients: int
    returning_share: float
    logged_after_share: float


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cursor = con.execute(sql)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def load_clients_data(warehouse_path: Path) -> ClientsData:
    with duckdb.connect(str(warehouse_path), read_only=True) as con:
        summary = con.execute(
            """
            select max(as_of_date), count(*) filter (where completed_visits > 0),
                   avg(is_returning::int) filter (where completed_visits > 0)
            from marts.dim_clients
            """
        ).fetchone()
        if summary is None or summary[0] is None:
            raise ValueError("The warehouse has no booking data yet. Run the pipeline first.")
        monthly = _rows(
            con,
            """
            select booked_month, service_family, family_label_es, revenue, completed_bookings,
                   clients, new_clients, avg_ticket
            from marts.agg_monthly_revenue order by booked_month
            """,
        )
        statuses = {
            r["cycle_status"]: {"clients": r["clients"], "avg_revenue": float(r["avg_revenue"] or 0)}
            for r in _rows(
                con,
                """
                select cycle_status, count(*) as clients, avg(lifetime_revenue) as avg_revenue
                from marts.dim_clients group by cycle_status
                """,
            )
        }
        families = _rows(con, "select * from marts.agg_retention_by_family")
        cross_sell = _rows(con, "select * from marts.agg_cross_sell")
        satisfaction = _rows(con, "select * from marts.agg_satisfaction_by_family order by responses desc")
        profitability = _rows(
            con, "select * from marts.agg_service_profitability order by margin_per_hour desc"
        )
        fortnights = _rows(
            con,
            """
            select * from marts.agg_finance_by_fortnight
            order by fortnight_year, fortnight_month, fortnight
            """,
        )
        weekdays = {
            int(r["iso_weekday"]): int(r["bookings"])
            for r in _rows(
                con,
                """
                select iso_weekday, count(*) as bookings
                from marts.fct_bookings where is_completed group by iso_weekday
                """,
            )
        }
        logged_after = con.execute("select avg((lead_time_days < 0)::int) from marts.fct_bookings").fetchone()
    return ClientsData(
        as_of=summary[0],
        monthly=monthly,
        statuses=statuses,
        families=families,
        cross_sell=cross_sell,
        satisfaction=satisfaction,
        profitability=profitability,
        fortnights=fortnights,
        weekdays=weekdays,
        served_clients=int(summary[1]),
        returning_share=float(summary[2] or 0),
        logged_after_share=float(logged_after[0] or 0) if logged_after else 0.0,
    )


def _pct(value: float) -> str:
    return f"{round(value * 100)} %"


def _months(data: ClientsData) -> list[date]:
    """Months to show: from the first month with real activity (10+ bookings) to the current one."""
    per_month: dict[date, int] = {}
    for r in data.monthly:
        per_month[r["booked_month"]] = per_month.get(r["booked_month"], 0) + int(r["completed_bookings"])
    active = sorted(m for m, n in per_month.items() if n >= 10)
    if not active:
        return sorted(per_month)
    return sorted(m for m in per_month if m >= active[0])


def _revenue(data: ClientsData, months: list[date]) -> float:
    return float(sum(r["revenue"] for r in data.monthly if r["booked_month"] in months))


def build_insights(data: ClientsData) -> list[tuple[str, str]]:
    insights: list[tuple[str, str]] = []
    fam = {f["service_family"]: f for f in data.families}
    due = data.statuses.get("due", {"clients": 0, "avg_revenue": 0.0})
    if due["clients"]:
        insights.append(
            (
                f"{int(due['clients'])} clientas ya deberían haber vuelto",
                "Según el retoque definido en la app para su último servicio, ya les toca y no tienen cita. "
                "En promedio cada "
                f"una ha dejado {money(due['avg_revenue'])}. Un recordatorio por WhatsApp esta semana es "
                "la acción con mejor retorno.",
            )
        )
    risk = int(data.statuses.get("at_risk", {}).get("clients", 0))
    lapsed = int(data.statuses.get("lapsed", {}).get("clients", 0))
    if risk or lapsed:
        insights.append(
            (
                f"{risk} en riesgo y {lapsed} que no han vuelto",
                "Las que están en riesgo llevan más de tres semanas pasadas de su retoque: un incentivo "
                "puntual (por ejemplo, "
                "un precio de retoque aunque ya no aplique) puede recuperarlas. A las que no han vuelto vale "
                "la pena preguntarles por qué: es información que ningún competidor tiene.",
            )
        )
    lashes = fam.get("lashes")
    if lashes and lashes["is_cycle_observed"] and lashes["cycle_days_used"] != lashes["expected_cycle_days"]:
        insights.append(
            (
                f"Sus clientas de pestañas vuelven cada {lashes['cycle_days_used']} días",
                f"No cada {lashes['expected_cycle_days']}, como suponía Lumen. Revisen que el retoque de los "
                f"servicios de pestañas en la app esté cerca de {lashes['cycle_days_used']} días.",
            )
        )
    pair = next(
        (c for c in data.cross_sell if c["base_family"] == "lashes" and c["other_family"] == "brows"), None
    )
    if pair and pair["clients_without_other"]:
        insights.append(
            (
                f"{pair['clients_without_other']} de {pair['base_clients']} clientas de pestañas nunca se "
                "han hecho cejas",
                "Ya confían en ustedes y vienen con frecuencia. Ofrecer cejas durante la cita de pestañas, o "
                "un combo, es la venta más fácil que tienen.",
            )
        )
    brows = fam.get("brows")
    if (
        lashes
        and brows
        and brows["repeat_rate"] is not None
        and lashes["repeat_rate"] is not None
        and float(brows["repeat_rate"]) < float(lashes["repeat_rate"]) * 0.7
    ):
        insights.append(
            (
                f"Solo el {_pct(float(brows['repeat_rate']))} de las clientas de cejas vuelve",
                f"En pestañas vuelve el {_pct(float(lashes['repeat_rate']))}. Vale la pena revisar con "
                "ellas qué pasa: resultado, precio o simplemente que nadie les recuerda volver.",
            )
        )
    if len(data.weekdays) >= 5:
        weekday_rows = sorted((d, n) for d, n in data.weekdays.items() if d <= 6)
        slow = sorted(weekday_rows, key=lambda x: x[1])[:2]
        insights.append(
            (
                f"{WEEKDAYS_ES[slow[0][0] - 1].capitalize()} y {WEEKDAYS_ES[slow[1][0] - 1]} son los días "
                "más flojos",
                f"Tuvieron {slow[0][1]} y {slow[1][1]} citas en todo el periodo. Son los días para "
                "promociones, workshops o para concentrar el trabajo administrativo.",
            )
        )
    responses = sum(int(r["responses"]) for r in data.satisfaction)
    if responses >= MIN_SURVEY_RESPONSES:
        rated = [r for r in data.satisfaction if r["responses"]]
        avg = sum(float(r["avg_rating"]) * int(r["responses"]) for r in rated) / responses
        completed = sum(int(r["completed_bookings"]) for r in data.satisfaction)
        low = sum(float(r["low_rating_share"]) * int(r["responses"]) for r in rated)
        worst = min(rated, key=lambda r: float(r["avg_rating"]))
        body = (
            f"Respondió el {_pct(responses / completed)} de las citas desde que empezó la encuesta. "
            f"{round(low)} respuestas fueron de 3 estrellas o menos"
        )
        body += (
            f"; la familia con la nota más baja es {worst['family_label_es'].lower()} "
            f"({float(worst['avg_rating']):.1f}). Lean sus comentarios en la app."
            if len(rated) > 1
            else "."
        )
        insights.append((f"Sus clientas les ponen {avg:.1f} de 5", body))
    insights.extend(_profitability_insights(data))
    months = _months(data)
    full = [m for m in months if (m.year, m.month) < (data.as_of.year, data.as_of.month)]
    if len(full) >= 6:
        last3, prev3 = full[-3:], full[-6:-3]
        now, before = _revenue(data, last3), _revenue(data, prev3)
        if before:
            change = now / before - 1
            insights.append(
                (
                    f"Ingresos {'al alza' if change >= 0 else 'a la baja'}: "
                    f"{'+' if change >= 0 else ''}{round(change * 100)} % trimestral",
                    f"{MONTHS_ES[last3[0].month - 1]}–{MONTHS_ES[last3[-1].month - 1]}: {money(now)}, contra "
                    f"{money(before)} en {MONTHS_ES[prev3[0].month - 1]}–{MONTHS_ES[prev3[-1].month - 1]}.",
                )
            )
    return insights


def _profitability_insights(data: ClientsData) -> list[tuple[str, str]]:
    """Which services leave the most per hour, which do not cover their fixed cost, and the supplies fund."""
    insights: list[tuple[str, str]] = []
    regular = [r for r in data.profitability if int(r["bookings"]) >= MIN_BOOKINGS_FOR_PROFITABILITY]
    if len(regular) >= 2:
        best, worst = regular[0], regular[-1]
        insights.append(
            (
                f"Una hora de {best['service_name']} deja {money(float(best['margin_per_hour']))}",
                "Es el servicio frecuente que más le deja al estudio por hora, después de comisión, "
                f"insumos y gastos fijos. En el otro extremo, {worst['service_name']} deja "
                f"{money(float(worst['margin_per_hour']))} por hora. Al llenar la agenda, prioricen "
                "los primeros.",
            )
        )
        losing = [r["service_name"] for r in regular if float(r["margin"]) < 0]
        if losing:
            insights.append(
                (
                    f"{len(losing)} servicios no cubren su parte de los gastos fijos",
                    f"{', '.join(losing)}: con la duración que tienen en la app, el tiempo que ocupan "
                    "cuesta más de lo que dejan. Si en la práctica duran menos, corrijan la duración en "
                    "Servicios; si no, vale la pena revisar su precio.",
                )
            )
    if len(data.fortnights) >= 4:
        income = sum(float(f["registered_income"]) for f in data.fortnights)
        allocated = sum(float(f["supplies_allocation"]) for f in data.fortnights)
        shares = [float(f["supplies_share_of_income"]) for f in data.fortnights]
        insights.append(
            (
                f"El fondo de insumos fue el {allocated / income:.1%} de los ingresos, pero muy irregular",
                f"Por quincena varió entre {min(shares):.1%} y {max(shares):.1%}, porque el porcentaje se "
                "aplica a lo que queda después de comisiones y gastos fijos: en una quincena floja casi no "
                "se aparta, aunque se hayan hecho servicios. Apartar un porcentaje fijo de los ingresos "
                f"(cerca del {allocated / income:.0%}) daría la misma plata, pero pareja y proporcional "
                "al trabajo.",
            )
        )
    return insights


def render_html(data: ClientsData) -> str:
    esc = html.escape
    months = _months(data)
    labels = [
        MONTHS_ES[m.month - 1] + ("*" if (m.year, m.month) == (data.as_of.year, data.as_of.month) else "")
        for m in months
    ]
    label_by_family = {r["service_family"]: r["family_label_es"] for r in data.monthly}
    series = []
    for family in FAMILY_ORDER:
        if family not in label_by_family:
            continue
        values = [
            float(
                sum(
                    r["revenue"]
                    for r in data.monthly
                    if r["booked_month"] == m and r["service_family"] == family
                )
            )
            for m in months
        ]
        series.append((label_by_family[family], values))
    revenue_chart = stacked_bars(labels, series, value_label="Ingresos por mes y familia de servicio")

    status_items = [
        (STATUS_ES[s], float(data.statuses[s]["clients"]), str(int(data.statuses[s]["clients"])))
        for s in STATUS_ES
        if s in data.statuses
    ]
    weekday_items = [
        (WEEKDAYS_ES[d - 1].capitalize(), float(n), f"{n} citas") for d, n in sorted(data.weekdays.items())
    ]

    full = [m for m in months if (m.year, m.month) < (data.as_of.year, data.as_of.month)]
    last3 = full[-3:]
    last3_revenue = _revenue(data, last3)
    tickets = [
        (float(r["avg_ticket"]), int(r["completed_bookings"]))
        for r in data.monthly
        if r["booked_month"] in last3 and r["avg_ticket"] is not None
    ]
    weighted_ticket = sum(t * n for t, n in tickets) / max(sum(n for _, n in tickets), 1)
    period = f"{MONTHS_ES[last3[0].month - 1]}–{MONTHS_ES[last3[-1].month - 1]}" if last3 else "—"

    family_rows = []
    totals = {
        r["service_family"]: (
            float(sum(x["revenue"] for x in data.monthly if x["service_family"] == r["service_family"])),
            int(
                sum(
                    x["completed_bookings"]
                    for x in data.monthly
                    if x["service_family"] == r["service_family"]
                )
            ),
        )
        for r in data.families
    }
    for family in FAMILY_ORDER:
        f = next((x for x in data.families if x["service_family"] == family), None)
        if f is None:
            continue
        revenue, bookings = totals[family]
        observed = f["observed_median_cycle_days"]
        family_rows.append(
            f"<tr><td>{esc(f['family_label_es'])}</td><td class='num'>{esc(money(revenue))}</td>"
            f"<td class='num'>{bookings}</td><td class='num'>{f['clients']}</td>"
            f"<td class='num'>{_pct(float(f['repeat_rate'] or 0))}</td>"
            f"<td class='num'>{f['expected_cycle_days']} d</td>"
            f"<td class='num'>{f'{observed:.0f} d' if observed is not None else '—'}"
            f"{' (' + str(f['observed_returns']) + ')' if f['observed_returns'] else ''}</td></tr>"
        )

    satisfaction_rows = "".join(
        f"<tr><td>{esc(r['family_label_es'])}</td><td class='num'>{r['responses']}</td>"
        f"<td class='num'>{_pct(float(r['response_rate']))}</td>"
        f"<td class='num'>{float(r['avg_rating']):.1f}</td>"
        f"<td class='num'>{_pct(float(r['five_star_share']))}</td>"
        f"<td class='num'>{_pct(float(r['low_rating_share']))}</td></tr>"
        for r in data.satisfaction
        if r["responses"]
    )
    satisfaction_html = (
        f"""<h2>Satisfacción de las clientas</h2>
<div class="table-wrap">
<table>
  <thead><tr><th>Familia</th><th class="num">Respuestas</th><th class="num">Respondió</th>
  <th class="num">Promedio</th><th class="num">5 estrellas</th><th class="num">3 o menos</th></tr></thead>
  <tbody>
{satisfaction_rows}
  </tbody>
</table>
</div>
"""
        if satisfaction_rows
        else ""
    )

    profitability_rows = "".join(
        f"<tr><td>{esc(r['service_name'])}</td><td>{esc(r['family_label_es'])}</td>"
        f"<td class='num'>{r['bookings']}</td><td class='num'>{esc(money(float(r['revenue'])))}</td>"
        f"<td class='num'>{esc(money(float(r['margin_per_booking'])))}</td>"
        f"<td class='num'>{esc(money(float(r['margin_per_hour'])))}</td>"
        f"<td class='num'>{_pct(float(r['margin_rate']))}</td></tr>"
        for r in data.profitability
        if int(r["bookings"]) >= MIN_BOOKINGS_FOR_PROFITABILITY
    )
    profitability_html = (
        f"""<h2>Qué deja cada servicio</h2>
<div class="table-wrap">
<table>
  <thead><tr><th>Servicio</th><th>Familia</th><th class="num">Citas</th><th class="num">Ingresos</th>
  <th class="num">Deja por cita</th><th class="num">Deja por hora</th><th class="num">Margen</th></tr></thead>
  <tbody>
{profitability_rows}
  </tbody>
</table>
</div>
"""
        if profitability_rows
        else ""
    )

    insights_html = "\n".join(
        f"<article class='insight'><h3>{esc(t)}</h3><p>{esc(b)}</p></article>"
        for t, b in build_insights(data)
    )
    month_name = f"{MONTHS_LONG_ES[data.as_of.month - 1]} de {data.as_of.year}"
    body = f"""
<section class="kpis">
  <div class="kpi"><b>{esc(money_short(last3_revenue))}</b><span>ingresos {esc(period)}</span></div>
  <div class="kpi"><b>{data.served_clients}</b><span>clientas atendidas</span></div>
  <div class="kpi"><b>{esc(_pct(data.returning_share))}</b><span>han vuelto al menos una vez</span></div>
  <div class="kpi"><b>{esc(money_short(weighted_ticket))}</b><span>ticket promedio {esc(period)}</span></div>
</section>

<h2>Qué hacer con esto</h2>
<section class="insights">
{insights_html}
</section>

<h2>Ingresos por mes</h2>
<div class="card">{revenue_chart}
<p class="notes">* {esc(MONTHS_ES[data.as_of.month - 1])}: mes en curso, datos hasta el
{data.as_of:%d/%m/%Y}.</p></div>

<h2>Dónde está cada clienta en su ciclo</h2>
<div class="card">{horizontal_bars(status_items)}</div>

<h2>Citas por día de la semana</h2>
<div class="card">{horizontal_bars(weekday_items)}</div>

<h2>Por familia de servicio</h2>
<div class="table-wrap">
<table>
  <thead><tr><th>Familia</th><th class="num">Ingresos</th><th class="num">Citas</th>
  <th class="num">Clientas</th><th class="num">Vuelven</th><th class="num">Ciclo supuesto</th>
  <th class="num">Ciclo real (retornos)</th></tr></thead>
  <tbody>
{"".join(family_rows)}
  </tbody>
</table>
</div>

{satisfaction_html}
{profitability_html}
<h2>Cómo leer este reporte</h2>
<div class="notes">
  <p><b>Ciclo:</b> días entre visitas de la misma familia de servicio. Con 20 o más retornos se usa el ciclo
  real de sus clientas; si no, el supuesto. En micropigmentación, la primera sesión tiene su retoque a los 45
  días y después el ciclo es anual.</p>
  <p><b>Estado de cada clienta:</b> su ciclo es el retoque definido en la app para el servicio de su última
  visita. Al día (dentro de su ciclo), le toca retoque (pasó su ciclo), en riesgo (más de 24 días pasada),
  no ha vuelto (más de 69 días pasada), o con cita ya agendada. Son las mismas reglas de la app.</p>
  <p><b>Satisfacción:</b> la encuesta que la app envía después de cada cita (de 1 a 5 estrellas). Lumen solo
  lee la calificación; los comentarios se leen en la app.</p>
  <p><b>Qué deja cada servicio:</b> lo cobrado menos la comisión, los insumos (lo que cada quincena aparta
  para reabastecer, repartido según lo cobrado) y los gastos fijos (repartidos por las horas de cita, con la
  duración de cada servicio en la app). Solo servicios con 10 o más citas en las quincenas con Finanzas.</p>
  <p><b>Privacidad:</b> Lumen no guarda nombres ni teléfonos; cada clienta es una clave anónima. Para saber
  quiénes son, la lista se consulta en la app del estudio.</p>
  <p><b>Calidad de los datos:</b> el {esc(_pct(data.logged_after_share))} de las citas se registró después de
  ocurrida, así que las horas pueden no ser exactas. Por eso este reporte analiza días, no horas.</p>
</div>
"""
    return page(
        title=f"Clientas y ventas · {month_name}",
        kicker="Lumen · Clientas y ventas",
        heading=f"Clientas y ventas, {month_name}",
        lead=f"Datos de la app de reservas del estudio hasta el {data.as_of:%d/%m/%Y}.",
        body=body,
    )


def write_clients_report(warehouse_path: Path, output_dir: Path) -> Path:
    data = load_clients_data(warehouse_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"clientes_{data.as_of:%Y-%m}.html"
    path.write_text(render_html(data), encoding="utf-8")
    return path
