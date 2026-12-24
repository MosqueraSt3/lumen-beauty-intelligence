# Lumen — project context

Market intelligence for a lash, brow and micropigmentation studio in Ibagué, Colombia. Steven owns the
business side and uses the results. It is also Steven's data engineering portfolio project, so quality and
documentation matter as much as results. Studio-specific context (names, paths, IDs) lives in the
git-ignored `CLAUDE.local.md`; never copy it into tracked files (ADR 0003).

## Commands

- `make check` — lint (ruff, sqlfluff), strict mypy, pytest, and the full dbt build on fictional data. Run before every commit.
- `make pipeline` — bookings snapshot → load → dbt build (Places excluded) → reports → serving.
- `make competition` — live Google Places analysis in a temp dir; keeps only place IDs (ADR 0006).
- `make bookings` — snapshot the booking app (read-only role, pseudonymised).
- `make report` — competition and clients reports in Spanish, `data/reports/*.html` (git-ignored).
- `make dashboard` / `make dashboard-demo` — Streamlit at http://localhost:8501, reading `data/serving` (ADR 0005).
  New dashboard data goes through `src/lumen/serving.py` (allowlist), never straight from the warehouse.
- `make dane` — yearly: download DANE projections (~130 MB) and extract the municipalities in `config/dane.toml`.
- `uv run lumen export calendar` (part of `make report`) — 2027 campaign calendar, `data/reports/campanas_2027.ics`.
  Calendar seeds come from `scripts/generate_calendar_seeds.py`; edit the script, not the CSVs, and rerun it.
- `make content` — weekly video ideas: brief from `data/serving` (aggregates, no money) → `claude -p` trends with
  web search → 5 ideas → `data/reports/contenido_<date>.html` (ADR 0009, `docs/content-workflow.md`). Tests use
  `--offline`; never call Claude in tests.
- `make airflow-up` — Airflow at http://localhost:8080. DAG `studio_daily` at 21:00: bookings, Umami, Search Console, Google Business and Instagram in parallel → load → dbt → clients report → serving. Bookings need the tunnel: `make tunnel-autostart` keeps it open on the Mac. The container restarts with Docker Desktop (`restart: unless-stopped`).
- On macOS the Makefile sets `SSL_CERT_FILE` (python.org Python lacks CA certs; dbt downloads a wheel at install)
  and adds Docker Desktop's bin to PATH.

## Rules

- Never call the real Google API in tests or demos; use `--offline` (fictional fixture) and `data/demo`.
- Never store Google Places content (anything but place IDs) on disk, in the warehouse, serving layer, reports,
  logs or notes; never map it on a non-Google map. Models tagged `google_places` run only in `lumen.competition`.
- Every billable call goes through `RequestBudget`. Don't add auto-retries around the census task.
- Raw files are immutable; the warehouse is rebuilt from them. Parse API payloads in dbt staging, not in Python.
- New dbt models get a YAML entry with descriptions and tests; marts get an enforced contract.
- No personal data in git or in public outputs (ADR 0003). No reviewer names, no client identifiers.
- Pin exact versions (uv.lock, Docker tags, pre-commit revs). Conventional commit messages.
- Code and docs in English; business reports for Steven in Spanish.
- Decisions that change the architecture get an ADR in `docs/adr/`.
- No hard-coded colours or fonts: reports, charts and the static map read the active brand (`lumen.brand`).
  `config/brand.toml` is the public default; the studio's brand lives only in git-ignored files (ADR 0007).
- The public demo reads `dashboard/demo` (synthetic); refresh it with `make demo-bundle`, never with real data.

## Roadmap

Phase 1 competitors (built: live on-demand analysis, ADR 0006) → 2 demand and calendar (Google Trends, DANE) → 3 client feedback (built: survey ratings per family; comment themes with an LLM pending) →
4 the studio's own bookings (built: daily DAG `studio_daily`, cycle status per client, clients report,
margin per service from the fortnightly finances, ADR 0008: amounts and percentages only, never expense names).
Phase 4 privacy rules are in ADR 0004: never widen `lumen_reader`'s grants or select personal columns.
Booking times are unreliable (most bookings are logged after the fact); analyse days, not hours.
