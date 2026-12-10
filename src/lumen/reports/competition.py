"""Competition report (Spanish, self-contained HTML) built from the competition marts.

Every number is read from ``marts.*`` of a temporary warehouse (see ``lumen.competition``); this module
only formats and explains them. It shows Google Places content, so the page carries Google Maps
attribution and its map is a Google static map (ADR 0006). The page is meant to be viewed, not archived.
"""

from __future__ import annotations

import base64
import html
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from lumen.brand import current_brand
from lumen.reports.layout import page

MONTHS_ES = [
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


@dataclass(frozen=True, slots=True)
class Competitor:
    place_id: str
    name: str
    segment: str
    is_own_studio: bool
    rating: float | None
    review_count: int
    weighted_rating: float | None
    weighted_rank: int
    has_website: bool
    latitude: float
    longitude: float
    google_maps_url: str | None
    distance_km: float | None


@dataclass(frozen=True, slots=True)
class ReportData:
    census_date: date
    businesses: int
    direct: list[Competitor]
    market_avg_rating: float
    rating_prior_reviews: int
    map_points: list[dict[str, Any]]

    @property
    def studio(self) -> Competitor | None:
        return next((c for c in self.direct if c.is_own_studio), None)

    @property
    def competitors(self) -> list[Competitor]:
        return [c for c in self.direct if not c.is_own_studio]


def load_report_data(warehouse_path: Path) -> ReportData:
    with duckdb.connect(str(warehouse_path), read_only=True) as con:
        rows = con.execute(
            """
            select place_id, place_name, segment, is_own_studio, rating, review_count, weighted_rating,
                   weighted_rank, has_website, latitude, longitude, google_maps_url, distance_km_to_studio
            from marts.mart_direct_competition
            order by weighted_rank, place_name
            """
        ).fetchall()
        summary = con.execute(
            """
            select max(last_seen_on), count(*) filter (where is_operational and not is_own_studio),
                   any_value(market_avg_rating), any_value(rating_prior_reviews)
            from marts.dim_competitors
            """
        ).fetchone()
        points = con.execute(
            """
            select place_name, segment, is_own_studio, is_direct_competitor, rating, review_count,
                   latitude, longitude
            from marts.dim_competitors
            where is_operational
            """
        ).fetchall()
    if summary is None or summary[0] is None:
        raise ValueError("The warehouse has no census yet. Run the pipeline first.")

    direct = [
        Competitor(
            place_id=r[0],
            name=r[1],
            segment=r[2],
            is_own_studio=bool(r[3]),
            rating=float(r[4]) if r[4] is not None else None,
            review_count=int(r[5]),
            weighted_rating=float(r[6]) if r[6] is not None else None,
            weighted_rank=int(r[7]),
            has_website=bool(r[8]),
            latitude=float(r[9]),
            longitude=float(r[10]),
            google_maps_url=r[11],
            distance_km=float(r[12]) if r[12] is not None else None,
        )
        for r in rows
    ]
    map_points = [
        {
            "name": p[0],
            "kind": "own" if p[2] else ("direct" if p[3] else "other"),
            "rating": float(p[4]) if p[4] is not None else None,
            "reviews": int(p[5]),
            "lat": float(p[6]),
            "lng": float(p[7]),
        }
        for p in points
    ]
    return ReportData(
        census_date=summary[0],
        businesses=int(summary[1]),
        direct=direct,
        market_avg_rating=float(summary[2]),
        rating_prior_reviews=int(summary[3]),
        map_points=map_points,
    )


def reviews_to_reach(
    target_weighted: float, rating: float, reviews: int, prior_mean: float, prior_reviews: int
) -> int | None:
    """Extra reviews at ``rating`` needed for the weighted rating to exceed ``target_weighted``.

    Solves (n * rating + m * prior_mean) / (n + m) > target for n. ``None`` when the target is out of
    reach at that rating, ``0`` when it is already exceeded.
    """
    if rating <= target_weighted:
        return None
    needed = prior_reviews * (target_weighted - prior_mean) / (rating - target_weighted)
    return max(0, math.floor(needed) + 1 - reviews)


def _fmt(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def build_insights(data: ReportData) -> list[tuple[str, str]]:
    """Plain-language findings with their numbers, most actionable first."""
    insights: list[tuple[str, str]] = []
    studio, rivals = data.studio, data.competitors
    if not rivals:
        return insights
    reviews = sorted(c.review_count for c in rivals)
    median_reviews = reviews[len(reviews) // 2]

    if studio is not None and studio.rating is not None:
        top3 = [c for c in data.direct if c.weighted_rank <= 3 and not c.is_own_studio]
        if studio.weighted_rank > 3 and top3:
            target = min(c.weighted_rating or 0.0 for c in top3)
            extra = reviews_to_reach(
                target, studio.rating, studio.review_count, data.market_avg_rating, data.rating_prior_reviews
            )
            if extra is not None:
                insights.append(
                    (
                        "Las reseñas son el camino más corto al podio",
                        f"Están en el puesto {studio.weighted_rank} de {len(data.direct)} con "
                        f"{studio.review_count} reseñas y {_fmt(studio.rating)} estrellas. Con unas "
                        f"{extra} reseñas más de 5 estrellas entrarían al top 3. Pedir la reseña al "
                        "terminar cada cita es la acción con mejor retorno este mes.",
                    )
                )
        insights.append(
            (
                "Tienen más reseñas que la mayoría",
                f"La mitad de los competidores directos tiene {median_reviews} reseñas o menos; "
                f"ustedes tienen {studio.review_count}. En Google, más reseñas recientes también "
                "mejoran la posición en las búsquedas locales.",
            )
        )
        if not studio.has_website:
            share = sum(c.has_website for c in rivals) / len(rivals)
            insights.append(
                (
                    "Agreguen su página web al perfil de Google",
                    f"El perfil de Google del estudio no tiene sitio web, y el {round(share * 100)} % de "
                    "los competidores directos sí lo tiene. Cuando la landing esté publicada, enlázala "
                    "desde el Perfil de Empresa de Google.",
                )
            )
        near = [c for c in rivals if c.distance_km is not None and c.distance_km <= 2]
        nearest = min(
            (c for c in rivals if c.distance_km is not None),
            key=lambda c: c.distance_km or 0.0,
            default=None,
        )
        if nearest is not None:
            insights.append(
                (
                    "Poca competencia directa alrededor del estudio",
                    f"Hay {len(near)} competidores directos a 2 km o menos. El más cercano es "
                    f"{nearest.name}, a {_fmt(nearest.distance_km)} km. La pauta con segmentación "
                    "geográfica alrededor del estudio compite con pocos anunciantes del mismo servicio.",
                )
            )

    leaders = sorted(rivals, key=lambda c: c.review_count, reverse=True)[:3]
    insights.append(
        (
            "Referentes para estudiar",
            "Los competidores directos con más reseñas son "
            + ", ".join(f"{c.name} ({c.review_count})" for c in leaders)
            + ". Vale la pena revisar sus precios, su Instagram y qué destacan sus clientas.",
        )
    )
    return insights


def render_html(data: ReportData, map_png: bytes | None = None) -> str:
    esc = html.escape
    month = f"{MONTHS_ES[data.census_date.month - 1]} de {data.census_date.year}"
    studio = data.studio
    insights = build_insights(data)

    def row(c: Competitor) -> str:
        name = esc(c.name)
        if c.google_maps_url:
            name = f'<a href="{esc(c.google_maps_url)}" target="_blank" rel="noopener">{name}</a>'
        segment = "Especialista" if c.segment == "specialist" else "Probable especialista"
        cls = ' class="own"' if c.is_own_studio else ""
        return (
            f"<tr{cls}><td class='num'>{c.weighted_rank}</td><td>{name}</td><td>{segment}</td>"
            f"<td class='num'>{_fmt(c.rating)}</td><td class='num'>{c.review_count}</td>"
            f"<td class='num'>{_fmt(c.weighted_rating, 2)}</td>"
            f"<td class='num'>{_fmt(c.distance_km) if not c.is_own_studio else '—'}</td></tr>"
        )

    top = [c for c in data.direct if c.weighted_rank <= 15]
    if studio is not None and studio not in top:
        top.append(studio)
    table = "\n".join(row(c) for c in top)
    insight_html = "\n".join(
        f"<article class='insight'><h3>{esc(t)}</h3><p>{esc(b)}</p></article>" for t, b in insights
    )
    position = f"{studio.weighted_rank} de {len(data.direct)}" if studio else "—"
    studio_reviews = str(studio.review_count) if studio else "—"
    palette = current_brand().document
    if map_png:
        map_html = (
            f'<img src="data:image/png;base64,{base64.b64encode(map_png).decode()}" '
            'alt="Mapa de Google con el estudio y sus competidores directos" '
            'style="width:100%;height:auto;border-radius:16px;border:1px solid var(--line)">'
            '<div class="legend">'
            f'<span><i class="dot" style="background:{palette.own}"></i>Su estudio (E)</span>'
            f'<span><i class="dot" style="background:{palette.others}"></i>Competidor directo</span></div>'
        )
    else:
        map_html = (
            "<p class='notes'>Mapa no disponible: activa la Maps Static API en Google Cloud y agrégala a las "
            "restricciones de la clave (con datos de demostración no se genera mapa).</p>"
        )

    body = f"""
<section class="kpis">
  <div class="kpi"><b>{data.businesses}</b><span>negocios de belleza encontrados</span></div>
  <div class="kpi"><b>{len(data.competitors)}</b><span>competidores directos</span></div>
  <div class="kpi"><b>{esc(position)}</b><span>su puesto por calificación ponderada</span></div>
  <div class="kpi"><b>{studio_reviews}</b><span>reseñas del estudio en Google</span></div>
</section>

<h2>Qué hacer con esto</h2>
<section class="insights">
{insight_html}
</section>

<h2>Mapa</h2>
{map_html}

<h2>Ranking de competidores directos</h2>
<div class="table-wrap">
<table>
  <thead><tr><th class="num">#</th><th>Negocio</th><th>Tipo</th><th class="num">Estrellas</th>
  <th class="num">Reseñas</th><th class="num">Ponderada</th><th class="num">Km al estudio</th></tr></thead>
  <tbody>
{table}
  </tbody>
</table>
</div>

<h2>Cómo leer este reporte</h2>
<div class="notes">
  <p><b>Calificación ponderada:</b> combina las estrellas con la cantidad de reseñas, para que un 5,0 con 2
  reseñas no quede por encima de un 4,8 con 200. Parte del promedio del mercado
  ({_fmt(data.market_avg_rating, 2)}) con un peso de {data.rating_prior_reviews} reseñas.</p>
  <p><b>Competidor directo:</b> su nombre menciona pestañas, cejas o micropigmentación, o Google lo muestra en
  al menos 3 búsquedas de esos servicios. Es una clasificación automática y puede tener errores.</p>
  <p><b>Límites:</b> solo incluye negocios con perfil en Google Maps; no incluye precios ni cuentas que
  trabajan solo por Instagram. Las distancias son en línea recta.</p>
</div>

<p class="notes">Datos de Google Maps. Se consultan en el momento y no se guardan.</p>
"""
    return page(
        title=f"Competencia en Ibagué · {month}",
        kicker="Lumen · Reporte de competencia",
        heading=f"Competencia en Ibagué, {month}",
        lead=(
            "Censo de estudios de belleza en Google Maps, con foco en pestañas, cejas y micropigmentación. "
            f"Consultado el {data.census_date:%d/%m/%Y}."
        ),
        body=body,
    )


def write_report_file(data: ReportData, path: Path, map_png: bytes | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(data, map_png), encoding="utf-8")
    return path
