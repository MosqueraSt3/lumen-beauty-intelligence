from datetime import UTC, date, datetime

from lumen.reports.calendar_ics import Campaign, _escape, _fold, render_ics

CAMPAIGN = Campaign(
    campaign_id="dia_madre_2027__lashes",
    event_name="Día de la Madre",
    event_date=date(2027, 5, 9),
    family="Pestañas",
    start=date(2027, 4, 25),
    approx=False,
    message="Bonos de regalo para mamá; combos madre e hija.",
    uplift_2026=1.23,
)


def test_escape_follows_rfc5545() -> None:
    assert _escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"


def test_fold_keeps_lines_within_75_octets_and_utf8_intact() -> None:
    line = "DESCRIPTION:" + "ñ" * 100
    folded = _fold(line)
    parts = folded.split("\r\n ")
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert "".join(parts) == line


def test_render_produces_an_all_day_event_per_campaign() -> None:
    ics = render_ics([CAMPAIGN], now=datetime(2026, 12, 9, tzinfo=UTC))
    unfolded = ics.replace("\r\n ", "")

    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert ics.endswith("END:VCALENDAR\r\n")
    assert "\n" not in ics.replace("\r\n", "")
    assert "DTSTART;VALUE=DATE:20270425" in unfolded
    assert "DTEND;VALUE=DATE:20270426" in unfolded
    assert "UID:dia_madre_2027__lashes@lumen" in unfolded
    assert "SUMMARY:Iniciar campaña: Día de la Madre · Pestañas" in unfolded
    assert "+23 %" in unfolded
    assert "combos madre e hija." in unfolded
    assert "regalo para mamá\\; combos" in unfolded


def test_approximate_dates_are_flagged() -> None:
    approx = Campaign(
        campaign_id="festival_2027__lashes",
        event_name="Festival",
        event_date=date(2027, 6, 26),
        family="Pestañas",
        start=date(2027, 6, 12),
        approx=True,
        message="Brilla.",
        uplift_2026=None,
    )
    assert "(fecha aprox.)" in render_ics([approx]).replace("\r\n ", "")
