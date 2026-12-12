"""Weekly content report (Spanish, self-contained HTML): five video ideas, the trends and the brief behind."""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path
from typing import Any

from lumen.reports.layout import page

EXTRA_STYLE = """<style>
  .idea { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 24px;
          margin: 16px 0; }
  .idea h3 { font-size: 21px; margin-bottom: 4px; }
  .idea .meta { color: var(--muted); font-size: 14px; margin: 0 0 16px; }
  .hook { background: var(--tint); border-left: 4px solid var(--accent); border-radius: 8px;
          padding: 12px 16px; margin: 0 0 16px; font-weight: 600; color: var(--ink); }
  .idea dl { display: grid; grid-template-columns: 170px 1fr; gap: 6px 16px; margin: 16px 0 0; }
  .idea dt { color: var(--muted); font-size: 14px; }
  .idea dd { margin: 0; }
  ol.scenes { margin: 0; padding-left: 22px; }
  ol.scenes li { margin-bottom: 8px; }
  ol.scenes small { display: block; color: var(--muted); }
  @media (max-width: 760px) { .idea dl { grid-template-columns: 1fr; } }
</style>"""


def _idea(n: int, idea: dict[str, Any]) -> str:
    esc = html.escape
    scenes = "".join(
        f"<li>{esc(s['shot'])}<small>Texto: «{esc(s['on_screen_text'])}» · Voz: «{esc(s['voiceover'])}»"
        "</small></li>"
        for s in idea["scenes"]
    )
    return f"""<article class="idea">
  <h3>{n}. {esc(idea["title"])}</h3>
  <p class="meta">{esc(idea["format"])} · Tendencia: {esc(idea["trend"])} ·
    Publicar: {esc(idea["publish_day"])}</p>
  <p class="hook">Gancho (3 s): {esc(idea["hook"])}</p>
  <ol class="scenes">{scenes}</ol>
  <dl>
    <dt>Servicio</dt><dd>{esc(idea["service"])}</dd>
    <dt>Público</dt><dd>{esc(idea["audience"])}</dd>
    <dt>Audio</dt><dd>{esc(idea["audio"])}</dd>
    <dt>Llamado a la acción</dt><dd>{esc(idea["cta"])}</dd>
    <dt>Por qué</dt><dd>{esc(idea["why"])}</dd>
  </dl>
</article>"""


def _link(url: str) -> str:
    esc = html.escape
    if url.startswith(("https://", "http://")):
        return f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(url.split("/")[2])}</a>'
    return esc(url)


def render_html(brief: dict[str, Any], trends: dict[str, Any], ideas: dict[str, Any]) -> str:
    esc = html.escape
    week = date.fromisoformat(brief["week_of"])
    cards = "".join(_idea(i, idea) for i, idea in enumerate(ideas["ideas"], start=1))
    trend_rows = "".join(
        f"<tr><td><b>{esc(t['name'])}</b><br><span class='notes'>{esc(t['format'])}</span></td>"
        f"<td>{esc(t['why_now'])}</td><td>{', '.join(_link(u) for u in t['sources'])}</td></tr>"
        for t in trends["trends"]
    )
    timing = brief["timing"]
    gaps = "".join(
        f"<li>{g['clients']} de {g['of']} clientas de {esc(g['clients_of'])} nunca han probado "
        f"{esc(g['never_tried'])}.</li>"
        for g in brief["cross_sell_gaps"]
    )
    upcoming = (
        "".join(
            f"<li>{esc(u['event'])} ({esc(u['event_date'])}): campaña del {esc(u['campaign_start'])} al "
            f"{esc(u['campaign_end'])}{' · ' + esc(u['family']) if u.get('family') else ''}.</li>"
            for u in brief["upcoming"]
        )
        or "<li>No hay fechas especiales en las próximas 6 semanas.</li>"
    )
    cycle = brief["clients_by_cycle"]
    women = f"{brief['audience']['women_15_64']:,}".replace(",", ".")
    body = f"""
<h2>Cinco ideas para esta semana</h2>
<p class="notes">Elige 2 o 3, grábalas antes de las citas y publícalas el día indicado. Antes de publicar,
revisa las reglas del manual de contenido: clientas en cámara solo con autorización de fotos y videos.</p>
{cards}
<h2>Tendencias de la semana</h2>
<div class="table-wrap"><table>
  <thead><tr><th>Tendencia</th><th>Por qué funciona ahora</th><th>Fuentes</th></tr></thead>
  <tbody>{trend_rows}</tbody>
</table></div>
<h2>Lo que dicen los datos del estudio</h2>
<div class="insights">
  <div class="insight"><h3>A quién hablarle</h3>
    <p>{women} mujeres de 15 a 64 años en {esc(brief["city"])}
    (DANE, {brief["audience"]["year"]}).</p></div>
  <div class="insight"><h3>Cuándo publicar</h3>
    <p>Días más flojos: {esc(", ".join(timing["slow_days"]))}.
    Más llenos: {esc(", ".join(timing["busy_days"]))}.
    Esta semana cae en los {esc(timing["this_week"])} del mes.</p></div>
  <div class="insight"><h3>Venta cruzada</h3><ul>{gaps}</ul></div>
  <div class="insight"><h3>Ciclo de las clientas</h3>
    <p>{cycle["due_for_retouch"]} les toca retoque, {cycle["at_risk"]} en riesgo y {cycle["lapsed"]} no han
    vuelto. Promociones solo por canales públicos a quienes no autorizaron mensajes.</p></div>
</div>
<h3 style="margin-top:24px">Fechas que vienen</h3>
<ul>{upcoming}</ul>
<div class="notes">
  <p><b>Cómo se hizo:</b> Lumen arma un resumen con cifras agregadas (sin datos de clientas ni dinero); Claude
  busca las tendencias en la web y cruza ambas cosas. Revisa cada idea antes de grabarla: es una propuesta,
  no una orden.</p>
</div>
"""
    return page(
        title=f"Ideas de contenido · semana del {week:%d/%m/%Y}",
        kicker="Lumen · Contenido",
        heading=f"Ideas de contenido, semana del {week:%d/%m}",
        lead=f"Tendencias de la semana cruzadas con los datos del estudio hasta el {brief['data_as_of']}.",
        body=body,
        head_extra=EXTRA_STYLE,
    )


def write_content_report(
    brief: dict[str, Any], trends: dict[str, Any], ideas: dict[str, Any], output_dir: Path
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"contenido_{brief['week_of']}.html"
    path.write_text(render_html(brief, trends, ideas), encoding="utf-8")
    return path
