"""The weekly content brief: what the studio's data says to talk about, to whom and when.

Built only from the serving layer (aggregates, no client or staff keys). Money never leaves this module:
margins are used to rank services, and only the ranking goes into the brief (ADR 0008, ADR 0009).
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

WEEKDAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTH_PARTS_ES = {
    "01-05": "días 1 a 5",
    "06-14": "días 6 a 14",
    "15-20": "días 15 a 20",
    "21-31": "días 21 a fin de mes",
}
CORE_AGE_GROUPS = ("15-24", "25-34", "35-44", "45-54", "55-64")
# Campaigns whose window opens within this many days are "coming up".
UPCOMING_DAYS = 42
# Services with fewer completed bookings are too noisy to rank by value per hour.
MIN_BOOKINGS_TO_RANK = 5
# A cross-sell gap is only worth a video when the base family has enough clients.
MIN_BASE_CLIENTS = 10
# Below this many survey answers an average says little.
MIN_SURVEY_RESPONSES = 10

RULES = (
    "Clientas en cámara solo si autorizaron fotos y videos en su consentimiento; si no, sin rostro.",
    "Nada que identifique a una clienta: ni nombres, ni chats, ni datos de la app.",
    "Nada de plata del estudio (ingresos, márgenes). Precios solo si se indica usar la lista vigente.",
    "Nada de promesas médicas ni de resultados garantizados.",
    "Nada sobre la competencia ni comparaciones con otros estudios.",
    "Cifras del estudio solo como totales o porcentajes.",
    "Audios solo de la biblioteca comercial: es una cuenta de empresa.",
    "Español de Colombia, tono cercano y cálido, marca elegante y sobria.",
)


def _rows(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    cursor = con.execute(sql, params or [])
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _part_of_month(day: date) -> str:
    if day.day <= 5:
        return "01-05"
    if day.day <= 14:
        return "06-14"
    if day.day <= 20:
        return "15-20"
    return "21-31"


def build_brief(serving_dir: Path, today: date) -> dict[str, Any]:
    """Assemble the brief from the Parquet files in ``serving_dir``. Raises FileNotFoundError if absent."""
    required = ("bookings", "market_size", "service_profitability", "cross_sell", "clients_by_status")
    for name in required:
        if not (serving_dir / f"{name}.parquet").exists():
            raise FileNotFoundError(serving_dir / f"{name}.parquet")

    def pq(name: str) -> str:
        return f"read_parquet('{serving_dir / f'{name}.parquet'}')"

    def has(name: str) -> bool:
        return (serving_dir / f"{name}.parquet").exists()

    with duckdb.connect() as con:
        totals = _rows(
            con,
            f"select min(booked_on) as since, max(snapshot_on) as as_of, "  # noqa: S608
            f"count(*) filter (where is_completed) as completed from {pq('bookings')}",
        )[0]
        weekdays = _rows(
            con,
            f"select iso_weekday, count(*) as bookings from {pq('bookings')} "  # noqa: S608
            "where is_completed group by 1 order by 1",
        )
        top_services = _rows(
            con,
            f"select service_name as service, family_label_es as family, count(*) as bookings "  # noqa: S608
            f"from {pq('bookings')} where is_completed and booked_on >= ? "
            "group by all order by bookings desc, service limit 5",
            [today - timedelta(days=180)],
        )
        ranked = _rows(
            con,
            f"select service_name as service, family_label_es as family, margin_per_hour "  # noqa: S608
            f"from {pq('service_profitability')} where bookings >= {MIN_BOOKINGS_TO_RANK} "
            "order by margin_per_hour desc",
        )
        year_row = _rows(
            con,
            f"select max(year) as y from {pq('market_size')} where year <= ?",  # noqa: S608
            [today.year],
        )[0]
        audience = _rows(
            con,
            f"select age_group, women from {pq('market_size')} where year = ? order by age_group",  # noqa: S608
            [year_row["y"]],
        )
        gaps = _rows(
            con,
            f"select base_family, other_family, base_clients, clients_without_other "  # noqa: S608
            f"from {pq('cross_sell')} where base_clients >= {MIN_BASE_CLIENTS} "
            "order by clients_without_other desc limit 3",
        )
        statuses = _rows(
            con,
            f"select cycle_status, sum(clients)::int as clients from {pq('clients_by_status')} group by 1",  # noqa: S608
        )
        retention = (
            _rows(
                con,
                f"select family_label_es as family, repeat_rate, observed_median_cycle_days "  # noqa: S608
                f"from {pq('retention_by_family')} order by clients desc",
            )
            if has("retention_by_family")
            else []
        )
        month_parts = (
            _rows(
                con,
                f"select month_part, index_vs_average from {pq('month_part_effect')} order by month_part",  # noqa: S608
            )
            if has("month_part_effect")
            else []
        )
        upcoming = (
            _rows(
                con,
                f"select event_name_es as event, event_date, kind, family_label_es as family, "  # noqa: S608
                f"campaign_start, campaign_end, message_es as message, uplift_2026 as uplift "
                f"from {pq('campaign_calendar')} where campaign_end >= ? and campaign_start <= ? "
                "order by campaign_start, event_date",
                [today, today + timedelta(days=UPCOMING_DAYS)],
            )
            if has("campaign_calendar")
            else []
        )
        satisfaction = (
            _rows(
                con,
                f"select sum(responses)::int as responses, "  # noqa: S608
                f"sum(avg_rating * responses) / nullif(sum(responses), 0) as avg_rating "
                f"from {pq('satisfaction')}",
            )[0]
            if has("satisfaction")
            else {"responses": 0, "avg_rating": None}
        )

    family_es = {
        "lashes": "Pestañas",
        "brows": "Cejas",
        "micropigmentation": "Micropigmentación",
        "waxing": "Depilación",
        "add_ons": "Adicionales",
    }
    by_day = sorted(weekdays, key=lambda r: r["bookings"])
    women = {r["age_group"]: int(r["women"]) for r in audience}
    lash = next((r for r in retention if r["family"] == "Pestañas"), None)
    status = {r["cycle_status"]: r["clients"] for r in statuses}
    part = _part_of_month(today)
    responses = int(satisfaction["responses"] or 0)
    avg_rating = satisfaction["avg_rating"]

    return {
        "week_of": today.isoformat(),
        "data_as_of": totals["as_of"].isoformat() if totals["as_of"] else None,
        "city": "Ibagué",
        "audience": {
            "year": year_row["y"],
            "women_15_64": sum(women.get(g, 0) for g in CORE_AGE_GROUPS),
            "women_by_age": [{"age_group": g, "women": women[g]} for g in CORE_AGE_GROUPS if g in women],
        },
        "studio_facts": {
            "completed_bookings": int(totals["completed"]),
            "since": totals["since"].isoformat() if totals["since"] else None,
            "lash_repeat_rate": round(float(lash["repeat_rate"]), 2) if lash else None,
            "lash_return_days": lash["observed_median_cycle_days"] if lash else None,
            "repeat_rate_by_service": [
                {"service": r["family"], "repeat_rate": round(float(r["repeat_rate"]), 2)} for r in retention
            ],
        },
        "top_services": top_services,
        "push": {
            "best_value_per_hour": [
                f"{r['service']} ({r['family']})" for r in ranked if r["margin_per_hour"] > 0
            ][:3],
            "do_not_discount": [
                f"{r['service']} ({r['family']})" for r in ranked if r["margin_per_hour"] <= 0
            ],
        },
        "cross_sell_gaps": [
            {
                "clients_of": family_es.get(r["base_family"], r["base_family"]),
                "never_tried": family_es.get(r["other_family"], r["other_family"]),
                "clients": int(r["clients_without_other"]),
                "of": int(r["base_clients"]),
            }
            for r in gaps
        ],
        "clients_by_cycle": {
            "due_for_retouch": status.get("due", 0),
            "at_risk": status.get("at_risk", 0),
            "lapsed": status.get("lapsed", 0),
        },
        "timing": {
            "bookings_by_weekday": [
                {"day": WEEKDAYS_ES[r["iso_weekday"] - 1], "bookings": int(r["bookings"])} for r in weekdays
            ],
            "slow_days": [WEEKDAYS_ES[r["iso_weekday"] - 1] for r in by_day[:2]],
            "busy_days": [WEEKDAYS_ES[r["iso_weekday"] - 1] for r in by_day[-2:]][::-1],
            "month_parts": [
                {
                    "part": MONTH_PARTS_ES.get(r["month_part"], r["month_part"]),
                    "vs_average": round(float(r["index_vs_average"]), 2),
                }
                for r in month_parts
            ],
            "this_week": MONTH_PARTS_ES[part],
        },
        "upcoming": [
            {
                **r,
                "event_date": r["event_date"].isoformat(),
                "campaign_start": r["campaign_start"].isoformat(),
                "campaign_end": r["campaign_end"].isoformat(),
                "uplift": round(float(r["uplift"]), 2) if r["uplift"] is not None else None,
            }
            for r in upcoming
        ],
        "satisfaction": (
            {"responses": responses, "avg_rating": round(float(avg_rating), 1)}
            if responses >= MIN_SURVEY_RESPONSES and avg_rating is not None
            else None
        ),
        "rules": list(RULES),
    }
