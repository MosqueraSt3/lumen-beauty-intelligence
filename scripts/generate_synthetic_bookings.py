"""Generate tests/fixtures/bookings_synthetic.json: SYNTHETIC booking data for tests and demos.

Nothing here comes from the studio. Services, prices, clients and bookings are invented, with realistic
behaviour (refill cycles per service family, some clients who stop coming, cancellations, no-shows) so the
dbt models and the client report have something meaningful to work on. Deterministic: same seed, same file.

    uv run python scripts/generate_synthetic_bookings.py
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

SEED = 20261209
START, END = date(2026, 4, 6), date(2026, 12, 5)
OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "bookings_synthetic.json"

rng = random.Random(SEED)  # noqa: S311 - synthetic test data, not cryptography


def uid() -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


CATEGORIES = [
    ("Pestañas clásicas", "clasica-y-volumen", 1),
    ("Volumen", "fibras-tecnologicas", 2),
    ("Cejas", "cejas", 3),
    ("Micropigmentación", "micropigmentacion", 4),
    ("Depilación", "depilacion-en-cera", 5),
    ("Adicionales", "adicionales", 6),
]
category_ids = {slug: uid() for _, slug, _ in CATEGORIES}

# (category slug, name, minutes, price, refill price, family cycle in days for synthetic behaviour)
SERVICES = [
    ("clasica-y-volumen", "Clásicas demo", 120, 80000, 45000, 21),
    ("fibras-tecnologicas", "Volumen demo 3D", 120, 95000, 50000, 21),
    ("fibras-tecnologicas", "Volumen demo 5D", 120, 105000, 55000, 21),
    ("cejas", "Henna demo", 60, 30000, None, 30),
    ("cejas", "Laminado demo", 60, 65000, None, 45),
    ("micropigmentacion", "Micro cejas demo", 180, 230000, 110000, 365),
    ("depilacion-en-cera", "Cera cejas demo", 45, 15000, None, 28),
    ("depilacion-en-cera", "Cera bozo demo", 30, 8000, None, 28),
    ("adicionales", "Retiro demo", 45, 15000, None, 0),
]
services = [
    {
        "service_id": uid(),
        "category_id": category_ids[slug],
        "service_name": name,
        "duration_minutes": minutes,
        "price": f"{price:.2f}",
        "retouch_price": f"{refill:.2f}" if refill else None,
        "retouch_interval_days": cycle or None,
        "requires_patch_test": slug == "micropigmentacion",
        "is_active": True,
        "created_at": "2026-04-01 12:00:00",
        "_cycle": cycle,
    }
    for slug, name, minutes, price, refill, cycle in SERVICES
]
staff = [
    {
        "staff_key": uid(),
        "is_active": True,
        "is_partner": True,
        "commission_pct": None,
        "created_at": "2026-04-01 12:00:00",
    },
    {
        "staff_key": uid(),
        "is_active": True,
        "is_partner": False,
        "commission_pct": "40.00",
        "created_at": "2026-04-01 12:00:00",
    },
]


def local_to_utc(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour)) + timedelta(hours=5)  # Bogota is UTC-5, no DST


def next_workday(day: date) -> date:
    while day.weekday() == 6:  # closed on Sundays
        day += timedelta(days=1)
    return day


clients: list[dict[str, object]] = []
bookings: list[dict[str, object]] = []
main_services = [s for s in services if s["_cycle"]]
for _ in range(75):
    client_id = uid()
    signup = START + timedelta(days=rng.randint(0, (END - START).days - 20))
    clients.append({"client_key": client_id, "created_at": f"{signup} 15:00:00"})
    service = rng.choice(main_services)
    cycle = int(str(service["_cycle"]))
    loyalty = rng.random()  # how likely she keeps coming back
    day = next_workday(signup + timedelta(days=rng.randint(0, 5)))
    visit = 0
    while day <= END:
        hour = rng.choice([9, 10, 11, 14, 15, 16, 17])
        roll = rng.random()
        status = "COMPLETED" if roll > 0.07 else ("CANCELLED" if roll > 0.015 else "NO_SHOW")
        is_retouch = visit > 0 and service["retouch_price"] is not None and rng.random() < 0.7
        price = service["retouch_price"] if is_retouch else service["price"]
        starts = local_to_utc(day, hour)
        ends = starts + timedelta(minutes=int(str(service["duration_minutes"])))
        bookings.append(
            {
                "booking_id": uid(),
                "client_key": client_id,
                "staff_key": rng.choice(staff)["staff_key"],
                "service_id": service["service_id"],
                "starts_at": f"{starts:%Y-%m-%d %H:%M:%S}",
                "ends_at": f"{ends:%Y-%m-%d %H:%M:%S}",
                "status": status,
                "is_retouch": is_retouch,
                "price_charged": price,
                "deposit_amount": "20000.00" if rng.random() < 0.3 else "0.00",
                "fine_amount": "10000.00" if status == "NO_SHOW" else "0.00",
                "created_at": f"{starts - timedelta(days=rng.randint(1, 7)):%Y-%m-%d %H:%M:%S}",
                "updated_at": f"{starts:%Y-%m-%d %H:%M:%S}",
            }
        )
        visit += 1
        if rng.random() > 0.35 + 0.6 * loyalty or cycle >= 365:
            break  # she stops coming
        day = next_workday(day + timedelta(days=max(7, round(rng.gauss(cycle, cycle * 0.25)))))

slots = []
day = START
while day <= END + timedelta(days=27):
    if day.weekday() != 6:
        for member in staff:
            slots.append(
                {
                    "slot_id": uid(),
                    "staff_key": member["staff_key"],
                    "slot_date": day.isoformat(),
                    "start_time": "09:00",
                    "end_time": "13:00" if day.weekday() == 5 else "18:00",
                    "is_blocked": rng.random() < 0.04,
                }
            )
    day += timedelta(days=1)

# Satisfaction surveys (phase 3) start on SURVEYS_FROM: some clients answer after a completed booking.
# Generated last so the data above does not change when this part does.
SURVEYS_FROM = date(2026, 9, 1)
RATING_WEIGHTS = {"micropigmentacion": (2, 3, 10, 30, 55), "default": (1, 2, 7, 25, 65)}
slug_by_category = {v: k for k, v in category_ids.items()}
category_of = {s["service_id"]: slug_by_category[s["category_id"]] for s in services}
reviews = []
for booking in bookings:
    starts = datetime.fromisoformat(str(booking["starts_at"]))
    if booking["status"] != "COMPLETED" or starts.date() < SURVEYS_FROM or rng.random() > 0.45:
        continue
    weights = RATING_WEIGHTS.get(category_of[str(booking["service_id"])], RATING_WEIGHTS["default"])
    reviews.append(
        {
            "review_id": uid(),
            "staff_key": booking["staff_key"],
            "booking_id": booking["booking_id"],
            "rating": rng.choices([1, 2, 3, 4, 5], weights=weights)[0],
            "is_visible": False,
            "created_at": f"{starts + timedelta(hours=rng.randint(3, 72)):%Y-%m-%d %H:%M:%S}",
        }
    )

# Fortnightly finances (ADR 0008), as the booking app records them: daily income per staff member (the
# completed bookings, with a few days not registered), fixed expenses and the fortnight's percentages.
# Synthetic: invented amounts. Generated last so the data above does not change when this part does.
reports, incomes, expenses, configs = [], [], [], []
income_by_day: dict[tuple[str, str], float] = {}
for b in bookings:
    if b["status"] == "COMPLETED":
        day = (datetime.fromisoformat(str(b["starts_at"])) - timedelta(hours=5)).date().isoformat()
        key = (day, str(b["staff_key"]))
        income_by_day[key] = income_by_day.get(key, 0.0) + float(str(b["price_charged"]))
month = date(START.year, START.month, 1)
while month <= END:
    for period in (1, 2):
        report_id = uid()
        reports.append({"report_id": report_id, "year": month.year, "month": month.month, "period": period})
        configs.append(
            {
                "report_id": report_id,
                "savings_pct": "10.00",
                "reinvestment_pct": "10.00",
                "supplies_pct": "24.00" if period == 1 else "15.00",
                "supplies_balance": "0.00",
                "supplies_deductions": "0.00",
            }
        )
        fixed = (380000, 60000, 45000) if period == 1 else (120000, 95000, 300000)
        for amount in fixed:
            expenses.append({"expense_id": uid(), "report_id": report_id, "amount": f"{amount:.2f}"})
        for (day, staff_key), amount in sorted(income_by_day.items()):
            d = date.fromisoformat(day)
            in_period = (d.day <= 15) == (period == 1)
            if (d.year, d.month) == (month.year, month.month) and in_period and rng.random() > 0.05:
                income = {"report_id": report_id, "staff_key": staff_key, "income_date": day}
                incomes.append(income | {"amount": f"{amount:.2f}"})
    month = date(month.year + month.month // 12, month.month % 12 + 1, 1)

# How each client heard of the studio (first booking; later ones are mostly RETURNING) and a few erased
# clients. A separate generator, so the data above stays exactly as it was.
extra = random.Random(SEED + 1)  # noqa: S311 - synthetic test data, not cryptography
FIRST_SOURCES = [
    "INSTAGRAM_VIDEO",
    "INSTAGRAM_OTHER",
    "TIKTOK",
    "FACEBOOK",
    "WEBSITE",
    "GOOGLE",
    "REFERRAL",
    "WHATSAPP_STATUS",
    "WALK_IN",
    "OTHER",
    None,
]
FIRST_WEIGHTS = [22, 10, 12, 4, 6, 12, 18, 6, 3, 2, 5]
seen: set[object] = set()
for booking in sorted(bookings, key=lambda b: str(b["starts_at"])):
    if booking["client_key"] in seen:
        booking["source"] = "RETURNING" if extra.random() < 0.6 else None
    else:
        seen.add(booking["client_key"])
        booking["source"] = extra.choices(FIRST_SOURCES, FIRST_WEIGHTS)[0]
for client in clients:
    client["is_erased"] = extra.random() < 0.04

doc = {
    "_comment": "SYNTHETIC data generated by scripts/generate_synthetic_bookings.py. Nothing is real.",
    "tables": {
        "bookings": sorted(bookings, key=lambda b: str(b["starts_at"])),
        "clients": clients,
        "staff": staff,
        "services": [{k: v for k, v in s.items() if not k.startswith("_")} for s in services],
        "service_categories": [
            {"category_id": category_ids[slug], "category_name": name, "slug": slug, "display_order": order}
            for name, slug, order in CATEGORIES
        ],
        "availability_slots": slots,
        "reviews": reviews,
        "financial_reports": reports,
        "daily_incomes": incomes,
        "report_expenses": expenses,
        "report_configs": configs,
    },
}
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(clients)} clients, {len(bookings)} bookings, {len(slots)} slots, {len(reviews)} reviews")
