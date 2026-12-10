"""Shared look of the reports: palette and typography from the active brand, and small SVG charts.

Charts are plain inline SVG built here, so reports are single self-contained files with no chart library.
"""

from __future__ import annotations

import html
from collections.abc import Sequence

from lumen.brand import Brand, current_brand

STYLE = """
  :root { --paper: %(paper)s; --surface: %(surface)s; --panel: %(panel)s; --ink: %(ink)s; --text: %(text)s;
          --muted: %(muted)s; --line: %(line)s; --accent: %(accent)s; --tint: %(tint)s; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--paper); color: var(--text); font: 16px/1.6 %(body)s; }
  .wrap { max-width: 1040px; margin: 0 auto; padding: 48px 24px 72px; }
  header p.kicker { margin: 0; color: var(--accent); font-weight: 600; letter-spacing: .12em;
                    text-transform: uppercase; font-size: 13px; font-family: %(numbers)s; }
  h1, h2, h3 { color: var(--ink); font-family: %(heading)s; letter-spacing: -.02em; }
  h1 { margin: 8px 0 8px; font-size: clamp(32px, 5vw, 48px); line-height: 1.05; font-weight: %(weight)s; }
  h2 { margin: 56px 0 16px; font-size: 26px; font-weight: %(weight)s; }
  h3 { margin: 0 0 6px; font-size: 18px; }
  .lead { color: var(--muted); max-width: 680px; margin: 0; }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 32px; }
  .kpi { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 18px 20px; }
  .kpi b { display: block; font-size: 34px; line-height: 1.1; font-weight: %(weight)s; color: var(--accent);
           font-family: %(numbers)s; }
  .kpi span { font-size: 14px; color: var(--muted); }
  .insights { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .insight { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
  .insight p { margin: 0; color: var(--muted); }
  .card { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%%; border-collapse: collapse; font-size: 15px; background: var(--surface);
          border-radius: 14px; overflow: hidden; border: 1px solid var(--line); }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line); }
  th { background: var(--panel); font-size: 13px; text-transform: uppercase; letter-spacing: .06em; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr.own td { background: var(--tint); font-weight: 600; }
  a { color: var(--accent); }
  a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  .notes { color: var(--muted); font-size: 14px; }
  .legend { display: flex; gap: 20px; flex-wrap: wrap; margin-top: 10px; font-size: 14px;
            color: var(--muted); }
  .dot { display: inline-block; width: 11px; height: 11px; border-radius: 50%%; margin-right: 6px;
         vertical-align: -1px; }
  svg text { font-family: %(body)s; fill: var(--muted); }
  @media (max-width: 760px) {
    .kpis { grid-template-columns: 1fr 1fr; }
    .insights { grid-template-columns: 1fr; }
  }
"""


def _stack(family: str) -> str:
    return f"'{family}', system-ui, sans-serif"


def style(brand: Brand) -> str:
    d = brand.document
    return STYLE % {
        "paper": d.paper,
        "surface": d.surface,
        "panel": d.panel,
        "ink": d.ink,
        "text": d.text,
        "muted": d.muted,
        "line": d.line,
        "accent": d.accent,
        "tint": d.tint,
        "body": _stack(brand.font_body),
        "heading": _stack(brand.font_heading),
        "numbers": _stack(brand.font_numbers),
        "weight": brand.heading_weight,
    }


def ramp() -> tuple[str, ...]:
    """Series colours of the active brand, most to least prominent."""
    return current_brand().document.ramp


def page(*, title: str, kicker: str, heading: str, lead: str, body: str, head_extra: str = "") -> str:
    esc = html.escape
    brand = current_brand()
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="{esc(brand.fonts_url)}">
{head_extra}
<style>{style(brand)}</style>
</head>
<body>
<div class="wrap">
<header>
  <p class="kicker">{esc(kicker)}</p>
  <h1>{esc(heading)}</h1>
  <p class="lead">{esc(lead)}</p>
</header>
{body}
</div>
</body>
</html>
"""


def money(value: float) -> str:
    """Colombian pesos: $1.234.567."""
    return "$" + f"{round(value):,}".replace(",", ".")


def money_short(value: float) -> str:
    """$1,2 M / $850 mil, for axis labels and KPIs."""
    if abs(value) >= 1_000_000:
        return "$" + f"{value / 1_000_000:.1f}".replace(".", ",") + " M"
    return f"${round(value / 1000)} mil"


def stacked_bars(
    categories: Sequence[str],
    series: Sequence[tuple[str, Sequence[float]]],
    *,
    height: int = 260,
    value_label: str = "",
) -> str:
    """Vertical stacked bars, one per category, with a total on top. Colors follow the brand's ramp."""
    colors = ramp()
    width, left, bottom, top = 720, 8, 28, 24
    totals = [sum(values[i] for _, values in series) for i in range(len(categories))]
    peak = max(totals, default=0) or 1
    slot = (width - left) / max(len(categories), 1)
    bar = slot * 0.62
    scale = (height - bottom - top) / peak
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(value_label)}" '
        f'style="width:100%;height:auto">'
    ]
    for i, category in enumerate(categories):
        x = left + i * slot + (slot - bar) / 2
        y = float(height - bottom)
        for s, (_, values) in enumerate(series):
            h = values[i] * scale
            if h > 0:
                y -= h
                parts.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="{h:.1f}" '
                    f'fill="{colors[s % len(colors)]}" rx="3"/>'
                )
        parts.append(
            f'<text x="{x + bar / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="12" '
            f'font-weight="600">{html.escape(money_short(totals[i]))}</text>'
        )
        parts.append(
            f'<text x="{x + bar / 2:.1f}" y="{height - 8}" text-anchor="middle" font-size="12">'
            f"{html.escape(category)}</text>"
        )
    parts.append("</svg>")
    legend = "".join(
        f'<span><i class="dot" style="background:{colors[s % len(colors)]}"></i>{html.escape(name)}</span>'
        for s, (name, _) in enumerate(series)
    )
    return "".join(parts) + f'<div class="legend">{legend}</div>'


def horizontal_bars(items: Sequence[tuple[str, float, str]], *, color: str | None = None) -> str:
    """Labelled horizontal bars: (label, value, value text). Default colour: the brand's first series."""
    color = color or ramp()[0]
    width, label_w, row = 720, 190, 34
    peak = max((v for _, v, _ in items), default=0) or 1
    height = row * len(items) + 8
    parts = [f'<svg viewBox="0 0 {width} {height}" style="width:100%;height:auto" role="img">']
    for i, (label, value, text) in enumerate(items):
        y = 4 + i * row
        w = (width - label_w - 90) * value / peak
        parts.append(
            f'<text x="0" y="{y + 21}" font-size="14">{html.escape(label)}</text>'
            f'<rect x="{label_w}" y="{y + 6}" width="{max(w, 2):.1f}" height="20" rx="4" fill="{color}"/>'
            f'<text x="{label_w + w + 8:.1f}" y="{y + 21}" font-size="13" font-weight="600">'
            f"{html.escape(text)}</text>"
        )
    parts.append("</svg>")
    return "".join(parts)
