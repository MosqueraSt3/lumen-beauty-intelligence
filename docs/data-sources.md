# Data sources

| Source | Phase | What we take | Access | Refresh | Notes |
|---|---|---|---|---|---|
| Google Places API (New), Text Search | 1 | Name, address, location, types, status, rating, rating count, website, Maps URL | API key, billing account | On demand, analysed live | Never stored; only place IDs kept (ADR 0006) |
| Google Maps Static API | 1 | Map image of the studio and direct competitors | Same key | Per live analysis | Required: Places results may only be mapped on a Google map |
| Colombian public holidays | 2 | Holidays 2026–2027 (Ley Emiliani) | `holidays` package → seed `co_holidays` | Yearly | Built (`scripts/generate_calendar_seeds.py`) |
| Commercial and local dates | 2 | Mother's Day, Amor y Amistad, Black Friday, primas, local festivals (approx.) | Rules in `scripts/generate_calendar_seeds.py` → seed `commercial_events` | Yearly | Built; festivals estimated from their holiday pattern until announced |
| Google Trends | 2 | Search interest by service, Tolima vs. Colombia | Official Google Trends API (access by application) | Monthly | Pending API access; the unofficial scraper is ruled out (ADR 0002) |
| DANE population projections | 2 | Ibagué by year, area, sex and single age (CNPV 2018 base, post-COVID update): market size | `PPED-AreaSexoEdadMun-2018-2042_VP.xlsx` (~130 MB) from dane.gov.co; not in the datos.gov.co API | Yearly (`make dane`) | Built; municipalities in `config/dane.toml`; SHA-256 kept with every row |
| Studio client feedback | 3 | Post-visit rating and comment, with consent | Booking app (`reviews` table) | Daily | Ratings built (`agg_satisfaction_by_family`); comments are not readable by `lumen_reader` yet. Replaces mining competitors' Google reviews, which the terms forbid |
| Meta Ad Library | 3 | Competitors' active ads | Public | Monthly | Planned |
| Studio booking app (PostgreSQL) | 4 | Bookings, services, prices, agenda slots; client and staff IDs pseudonymised | Read-only role `lumen_reader` (column grants) | Daily | Built; see ADR 0004 |
