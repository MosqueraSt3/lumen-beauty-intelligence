# Lumen

Market intelligence for a lash and brow studio in Ibagué, Colombia. Lumen collects public market data and the studio's own bookings, models them with dbt and turns them into decisions: where and when to advertise, what to say in campaigns, and which clients to bring back.

Most beauty studios decide by intuition. Lumen is the data engineering layer that lets a small studio decide with evidence, on a budget of zero, without storing anyone's personal data and within the terms of every API it uses.

**Live demo** (synthetic data): https://lumen-beauty-intelligence.streamlit.app

![Dashboard summary on synthetic data](docs/img/dashboard-resumen.jpg)

> Every number, client and business in this repository, its screenshots and its demo is fictional. The real data stays on the studio's machine ([ADR 0003](docs/adr/0003-data-and-privacy.md)).

## What it answers

| Phase | Question | Decision it informs | Status |
|---|---|---|---|
| 1 | How many lash and brow studios are there in Ibagué, where, and how well rated? | Where to advertise, competitive positioning | Built: live, on-demand analysis (Google content is never stored) |
| 2 | When should each campaign start, which dates move demand, and how big is the market? | Campaign calendar (.ics), market size | Built from own bookings, the Colombian calendar and DANE; Google Trends pending API access |
| 3 | What do our clients praise and ask us to improve? | Service quality, campaign messaging | In progress: post-visit survey ratings per service family (built); comment themes with an LLM (planned). Competitors' Google reviews cannot be stored or mined |
| 4 | Which of our clients are due for a refill or have stopped coming? | Retention campaigns, cross-selling | Built: daily snapshot, refill cycle status per client, clients report, margin per service and per hour from the app's fortnightly finances |

## Engineering highlights

- **Privacy by design, in three independent layers.** The booking database is read through a role with column-level grants that cannot see names, contacts or notes; every extraction query lists its columns and a test rejects personal ones; client IDs are pseudonymised with HMAC before anything is written ([ADR 0004](docs/adr/0004-client-data-privacy.md)).
- **Compliance as an architecture constraint.** Google's terms forbid storing Places content, so the competitor analysis runs end to end (census, load, dbt models and tests, report) in a temporary directory that is deleted on success or failure; only place IDs persist. Tests assert nothing is left behind ([ADR 0006](docs/adr/0006-google-maps-platform-terms.md)).
- **Hard cost limits.** Every billable call goes through a request budget with a per-run cap, retries included; the census stays inside Google's free tier ([ADR 0002](docs/adr/0002-official-apis-and-cost-control.md)).
- **Tested, documented models.** 27 dbt models (staging → intermediate → marts) with descriptions and data tests, and enforced contracts on the competition marts; the full build runs in CI on synthetic data.
- **Immutable raw layer.** Raw files are append-only JSONL partitioned by ingest date; the DuckDB warehouse can be rebuilt from them at any time. API payloads are parsed in dbt staging, not in Python.
- **A serving layer between the warehouse and the UI.** The dashboard reads allowlisted Parquet exports, never the warehouse ([ADR 0005](docs/adr/0005-dashboard-streamlit-on-a-serving-layer.md)).
- **One codebase, two deployments.** The studio runs this same code with its real data and its own brand, both kept out of git; this public version runs on synthetic data with the author's brand ([ADR 0007](docs/adr/0007-public-and-private-deployments.md)).
- **Strict tooling.** ruff, sqlfluff, strict mypy, pytest, gitleaks and exact version pins (uv.lock, Docker tags, pre-commit revisions).

## Architecture

```
 Sources                    Ingestion (Python)        Raw (bronze)                 Models (dbt on DuckDB)          Use
 ───────                    ──────────────────        ────────────                 ──────────────────────          ───
 Booking app (PostgreSQL, ─► lumen bookings      ─►  data/raw/<source>/<dataset>/ ─► staging → intermediate → marts ─► reports (HTML, .ics),
 read-only, pseudonymised)  DANE projections          ingest_date=YYYY-MM-DD/      tested, documented, contracts     serving layer → dashboard
 Colombian calendar          offline fixture mode      <run_id>.jsonl (immutable)

 Google Places API (New) ─► lumen competition: census → load → dbt (tag google_places) → report, all in a temp dir,
                            budget-capped; only place IDs are kept.

 Orchestration: Airflow (Docker) runs the nightly DAG `studio_daily`: bookings, Umami, Search Console, Google Business and Instagram → load → dbt build → clients report → serving. `make tunnel-autostart` keeps the tunnel to the booking app open on the Mac.
```

## Screenshots (synthetic data)

| Clients due for a refill | 2027 campaign calendar | Competition (fictional businesses) |
|---|---|---|
| ![Clients](docs/img/dashboard-clientas.jpg) | ![Calendar](docs/img/dashboard-calendario.jpg) | ![Competition](docs/img/dashboard-competencia.jpg) |

The dashboard and reports are in Spanish, for the studio; code and documentation are in English. Colours, fonts and logo come from `config/brand.toml`; a private deployment points `LUMEN_BRAND_FILE` at its own file.

## Decisions

| ADR | Decision |
|---|---|
| [0001](docs/adr/0001-local-first-stack.md) | Local-first stack: Python, DuckDB, dbt and Airflow |
| [0002](docs/adr/0002-official-apis-and-cost-control.md) | Official APIs only, with hard cost limits |
| [0003](docs/adr/0003-data-and-privacy.md) | Data stays out of git; client data is personal data |
| [0004](docs/adr/0004-client-data-privacy.md) | Client data: read-only, column-level grants and pseudonymisation |
| [0005](docs/adr/0005-dashboard-streamlit-on-a-serving-layer.md) | Dashboard: Streamlit on a Parquet serving layer |
| [0006](docs/adr/0006-google-maps-platform-terms.md) | Comply with Google Maps Platform terms: live analysis, no stored Places content |
| [0007](docs/adr/0007-public-and-private-deployments.md) | One codebase, a public and a private deployment |
| [0008](docs/adr/0008-studio-finances.md) | Studio finances: amounts and percentages only |
| [0009](docs/adr/0009-content-ideas-with-an-llm.md) | Weekly content ideas with an LLM, from aggregates only |

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/), Docker (for Airflow), Python 3.13 (uv installs it if missing).

```bash
make setup           # install locked dependencies and git hooks
make demo            # full pipeline on FICTIONAL data: bookings → warehouse → dbt build → reports
make dashboard-demo  # dashboard on the synthetic data at http://localhost:8501
make check           # lint, types, tests and dbt tests
```

Real data: copy `.env.example` to `.env` and fill it in (see `docs/google-places-setup.md`), then:

```bash
make tunnel        # SSH tunnel to the published booking app's database (nothing opened on the server)
make umami         # landing page visits from Umami (share link in .env)
make search-console  # Google searches that show the studio (OAuth files in secrets/)
make google-business # Google Business Profile: views, actions, search terms, review stars
make instagram       # Instagram: account reach, posts, followers and their demographics
make pipeline      # booking snapshot → Umami → warehouse → dbt build → reports → dashboard data
make competition   # live competitor analysis from Google; keeps only place IDs (ADR 0006)
make dashboard     # dashboard on real data
make airflow-up    # scheduled runs at http://localhost:8080
make content       # weekly video ideas: studio data + this week's trends, via Claude (ADR 0009)
```

Reports are written to `data/reports/`: `clientes_<YYYY-MM>.html` (daily) and `campanas_<YYYY>.ics`, the campaign calendar to import into Google Calendar. The competition report is generated live and never saved. `make content` writes `contenido_<date>.html`, five short-video ideas with hook and shot list; how it works is in [docs/content-workflow.md](docs/content-workflow.md).

The public demo reads the synthetic serving layer bundled in `dashboard/demo` (refresh it with `make demo-bundle`) and installs from `dashboard/requirements.txt` on Streamlit Community Cloud.

## Cost control

- The competitor census runs **on demand**, never on a schedule.
- Every run has a hard request cap (`LUMEN_PLACES_MAX_REQUESTS_PER_RUN`, default 200). Retries count against it.
- The field mask asks only for the fields used.
- Recommended in Google Cloud: a daily quota on the Places API and a budget alert at USD 1.

## Data and privacy

- `data/`, `.env` and dbt artifacts are git-ignored. Results never go into the repository.
- Only official APIs are used, within their terms. No scraping.
- Tests and demos use synthetic bookings (`scripts/generate_synthetic_bookings.py`) and fictional places (`tests/fixtures/`). None of those clients or businesses exist.

## Project layout

```
src/lumen/          Python package: sources, raw storage, warehouse loader, reports, CLI
config/             Business configuration (census area, grid, queries, DANE filter)
dbt/                dbt project: staging, intermediate and mart models, seeds, tests
airflow/dags/       Airflow DAGs
docker/             Airflow image
dashboard/          Streamlit dashboard (reads the serving layer) and its bundled demo data
docs/               ADRs, data sources and screenshots
scripts/            Seed and synthetic data generators, read-only database role
tests/              Unit and end-to-end tests, fictional fixtures
```

## License

[MIT](LICENSE)
