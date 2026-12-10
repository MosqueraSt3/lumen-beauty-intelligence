# 0006 — Comply with Google Maps Platform terms: live analysis, no stored Places content

- Status: accepted
- Date: 2026-12-09
- Supersedes: the storage parts of ADR 0002 for Google Places

## Context

Phase 1 stored every Places API response as immutable raw files, built monthly history (review growth per
competitor) and drew competitors on OpenStreetMap and Carto base maps. Reviewing the terms before phase 3
showed this breaks the [Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies):

- Places content (names, ratings, addresses, reviews…) must not be pre-fetched, cached or stored; the
  place ID is exempt.
- Places results shown on a map must be shown on a Google map, with Google's attribution.

The original plan for phase 3, mining competitors' Google reviews, would have broken the same rules.

## Decision

- **Only place IDs are kept**, in `data/registry/google_place_ids.csv`, with our own first/last-seen dates.
- **The competition analysis runs live** (`lumen competition report`, dashboard button): census, load, the
  same dbt models and tests (tag `google_places`) and the report all happen in a temporary directory that is
  deleted when the run ends, success or failure. Results live in memory (or a single temp HTML view that is
  overwritten on every run).
- **The persistent warehouse never contains Places content**: Places models are excluded from every
  persistent build (`--exclude tag:google_places`), the loader does not load them, and the serving layer does
  not export them. The monthly census DAG was removed.
- **Maps are Google maps**: the Maps Static API image, fetched server-side, carries Google's attribution.
- **No competitor history** (review growth over time) and **no mining of competitors' reviews**. Phase 3
  analyses the studio's own client feedback instead.
- Data stored before this decision was deleted on 2026-12-09, after saving its place IDs.

## Consequences

- Every competition view costs a census (~70 requests, capped at 200) instead of reading stored data.
- Tests assert that a live run, successful or failed, leaves no files behind.
- The dbt competition models and tests are unchanged; only where they run changed.
