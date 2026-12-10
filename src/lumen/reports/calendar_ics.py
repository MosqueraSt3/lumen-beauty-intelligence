"""Export the campaign calendar as an iCalendar (.ics) file for Google Calendar, Apple Calendar or Outlook.

Each campaign becomes an all-day event on the day it should start, with the date it prepares for and the
suggested message. Follows RFC 5545: CRLF line endings, escaped text and lines folded at 75 octets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb

PRODID = "-//Lumen//Campaign calendar//ES"


@dataclass(frozen=True, slots=True)
class Campaign:
    campaign_id: str
    event_name: str
    event_date: date
    family: str
    start: date
    approx: bool
    message: str
    uplift_2026: float | None


def load_campaigns(warehouse_path: Path) -> list[Campaign]:
    with duckdb.connect(str(warehouse_path), read_only=True) as con:
        rows = con.execute(
            """
            select campaign_id, event_name_es, event_date, family_label_es, campaign_start,
                   date_confidence = 'approx', message_es, uplift_2026
            from marts.mart_campaign_calendar
            order by campaign_start, event_date, family_label_es
            """
        ).fetchall()
    return [
        Campaign(
            campaign_id=r[0],
            event_name=r[1],
            event_date=r[2],
            family=r[3],
            start=r[4],
            approx=bool(r[5]),
            message=r[6],
            uplift_2026=float(r[7]) if r[7] is not None else None,
        )
        for r in rows
    ]


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Fold a content line at 75 octets (RFC 5545 §3.1) without splitting UTF-8 characters."""
    out: list[str] = []
    current = b""
    for char in line:
        encoded = char.encode("utf-8")
        limit = 75 if not out else 74  # continuation lines start with a space
        if len(current) + len(encoded) > limit:
            out.append(current.decode("utf-8"))
            current = b""
        current += encoded
    out.append(current.decode("utf-8"))
    return "\r\n ".join(out)


def render_ics(campaigns: list[Campaign], *, now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Campañas del estudio",
        "X-WR-TIMEZONE:America/Bogota",
    ]
    for c in campaigns:
        approx = " (fecha aprox.)" if c.approx else ""
        hint = (
            f"\nEn 2026 las 2 semanas previas tuvieron {round((c.uplift_2026 - 1) * 100):+d} % de citas."
            if c.uplift_2026 is not None
            else ""
        )
        description = (
            f"Fecha: {c.event_date:%d/%m/%Y}{approx}.\nServicio: {c.family}.\nIdea: {c.message}{hint}"
        )
        lines += [
            "BEGIN:VEVENT",
            f"UID:{c.campaign_id}@lumen",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{c.start:%Y%m%d}",
            f"DTEND;VALUE=DATE:{c.start + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(f'Iniciar campaña: {c.event_name} · {c.family}{approx}')}",
            f"DESCRIPTION:{_escape(description)}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def write_calendar(warehouse_path: Path, output_dir: Path) -> tuple[Path, int]:
    campaigns = load_campaigns(warehouse_path)
    if not campaigns:
        raise ValueError("The campaign calendar is empty. Run the pipeline first.")
    output_dir.mkdir(parents=True, exist_ok=True)
    year = campaigns[0].event_date.year
    path = output_dir / f"campanas_{year}.ics"
    path.write_bytes(render_ics(campaigns).encode("utf-8"))
    return path, len(campaigns)
