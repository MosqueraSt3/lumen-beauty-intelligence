"""Generate the calendar seeds for phase 2 (campaign calendar).

    uv run python scripts/generate_calendar_seeds.py

- dbt/seeds/co_holidays.csv: Colombian public holidays (Ley Emiliani included) from the `holidays` package.
- dbt/seeds/commercial_events.csv: commercial and local dates that drive beauty demand. Rule-based dates
  (nth weekday of a month, fixed days) are exact. Local festivals and graduation seasons are estimated
  from their historical pattern and marked `approx` until the organisers announce them; announced dates
  go in CONFIRMED.

Event dates are when the demand peaks (a festival's first day), because each campaign ends the day before.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import holidays

YEARS = (2026, 2027)
SEEDS = Path(__file__).resolve().parents[1] / "dbt" / "seeds"


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th ``weekday`` (Monday=0) of a month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def holiday(year: int, name: str) -> date:
    """Date of a Colombian public holiday, as observed (Ley Emiliani moves most to a Monday)."""
    return holidays.country_holidays("CO", years=year).get_named(name)[0]


def week_before(year: int, holiday_name: str) -> date:
    """Monday a week before a holiday Monday: Ibagué's festivals run the week that ends on that puente.

    Festival Nacional de la Música Colombiana ends on the San José puente (2022: 14-21 Mar, 2024: 18-25 Mar,
    2025: 17-24 Mar, 2026: 15-23 Mar); Festival Folclórico Colombiano on the San Pedro puente
    (2026: 22-29 Jun).
    """
    return holiday(year, holiday_name) - timedelta(days=7)


# Dates announced by the organisers or the official school calendar. They override the estimate.
CONFIRMED: dict[tuple[str, int], date] = {
    ("festival_musica_ibague", 2026): date(2026, 3, 15),
    ("festival_folclorico", 2026): date(2026, 6, 22),
}


def black_friday(year: int) -> date:
    return nth_weekday(year, 11, 3, 4) + timedelta(days=1)  # day after the 4th Thursday of November


# (event_key, name, families, kind, message, date rule -> (date, confidence))
EVENTS = [
    (
        "dia_mujer",
        "Día de la Mujer",
        "lashes|brows|micropigmentation|waxing",
        "commercial",
        "Mensaje de autocuidado y bonos de regalo.",
        lambda y: (date(y, 3, 8), "exact"),
    ),
    (
        "festival_musica_ibague",
        "Festival Nacional de la Música Colombiana (Ibagué)",
        "lashes|brows",
        "local",
        "Lucirse en el festival: agenda prioritaria esa semana.",
        lambda y: (week_before(y, "Día de San José"), "approx"),
    ),
    (
        "semana_santa",
        "Semana Santa",
        "lashes|brows",
        "season",
        "Lista para las vacaciones: pestañas que duran todo el viaje.",
        lambda y: (
            holidays.country_holidays("CO", years=y).get_named("Jueves Santo")[0] - timedelta(days=4),
            "exact",
        ),
    ),
    (
        "dia_madre",
        "Día de la Madre",
        "lashes|brows|micropigmentation|waxing",
        "commercial",
        "Bonos de regalo para mamá; combos madre e hija.",
        lambda y: (nth_weekday(y, 5, 6, 2), "exact"),
    ),
    (
        "grados_mitad_ano",
        "Temporada de grados (mitad de año)",
        "lashes|brows|micropigmentation",
        "season",
        "Look para el grado y las fotos.",
        lambda y: (date(y, 6, 15), "approx"),
    ),
    (
        "festival_folclorico",
        "Festival Folclórico Colombiano (Ibagué)",
        "lashes|brows",
        "local",
        "Brilla en el festival.",
        lambda y: (week_before(y, "San Pedro y San Pablo"), "approx"),
    ),
    (
        "prima_junio",
        "Prima de mitad de año",
        "lashes|brows|micropigmentation|waxing",
        "payday",
        "Date el gusto con tu prima: paquetes y micropigmentación.",
        lambda y: (date(y, 6, 30), "exact"),
    ),
    (
        "amor_amistad",
        "Amor y Amistad",
        "lashes|brows",
        "commercial",
        "Bonos para regalar a la amiga o la pareja.",
        lambda y: (nth_weekday(y, 9, 5, 3), "exact"),
    ),
    (
        "halloween",
        "Halloween",
        "lashes",
        "commercial",
        "Efectos fantasía y pestañas de color.",
        lambda y: (date(y, 10, 31), "exact"),
    ),
    (
        "black_friday",
        "Black Friday",
        "lashes|brows|micropigmentation|waxing",
        "commercial",
        "Paquetes prepagados y bonos con descuento.",
        lambda y: (black_friday(y), "exact"),
    ),
    (
        "grados_fin_ano",
        "Temporada de grados (fin de año)",
        "lashes|brows|micropigmentation",
        "season",
        "Look para el grado y las fotos.",
        # School graduations happen in the last week of classes. Ibagué's public school year ends the last
        # Sunday of November (2027: 28 Nov, Resolución 1700-3181 of 2026): that week starts on the 4th Monday.
        lambda y: (nth_weekday(y, 11, 0, 4), "approx"),
    ),
    (
        "prima_diciembre",
        "Prima de diciembre",
        "lashes|brows|micropigmentation|waxing",
        "payday",
        "Date el gusto con tu prima.",
        lambda y: (date(y, 12, 20), "exact"),
    ),
    (
        "navidad",
        "Navidad",
        "lashes|brows",
        "season",
        "Lista para las fiestas: agenda de diciembre.",
        lambda y: (date(y, 12, 24), "exact"),
    ),
    (
        "ano_nuevo",
        "Año Nuevo",
        "lashes|brows",
        "season",
        "Empieza el año con la mirada lista.",
        lambda y: (date(y, 12, 31), "exact"),
    ),
]


def main() -> None:
    with (SEEDS / "co_holidays.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["holiday_date", "holiday_name"])
        for day, name in sorted(holidays.country_holidays("CO", years=YEARS, language="es").items()):
            writer.writerow([day.isoformat(), name])

    with (SEEDS / "commercial_events.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "event_id",
                "event_key",
                "event_name_es",
                "event_date",
                "date_confidence",
                "kind",
                "families",
                "message_es",
            ]
        )
        for year in YEARS:
            for key, name, families, kind, message, rule in EVENTS:
                day, confidence = rule(year)
                if (key, year) in CONFIRMED:
                    day, confidence = CONFIRMED[key, year], "exact"
                writer.writerow(
                    [f"{key}_{year}", key, name, day.isoformat(), confidence, kind, families, message]
                )
    print(f"Wrote {SEEDS / 'co_holidays.csv'} and {SEEDS / 'commercial_events.csv'}")


if __name__ == "__main__":
    main()
