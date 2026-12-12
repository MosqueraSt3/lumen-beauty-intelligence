# Content workflow

Every week Lumen proposes five short-video ideas for the studio: this week's trends in beauty videos, crossed
with what the studio's own data says to talk about, to whom and when. A person picks two or three, records
and publishes them. The decision behind it is [ADR 0009](adr/0009-content-ideas-with-an-llm.md).

```mermaid
flowchart LR
    S[(Serving layer<br/>aggregates)] --> B[Brief<br/>no money, no keys]
    B --> T[Claude: trends<br/>WebSearch, WebFetch]
    B --> I[Claude: 5 ideas<br/>no tools]
    T --> I
    I --> R[Report<br/>contenido_week.html]
    R --> P[Pick, record, publish]
    P -. booking app: how did you hear of us .-> M[Monthly review]
    M -. adjusts rules and targets .-> B
```

## Run it

```bash
make pipeline   # refresh the serving layer first (bookings → dbt → serving)
make content    # brief → trends → ideas → data/reports/contenido_<date>.html
```

Options: `uv run lumen content ideas --week-of 2027-01-04 --model sonnet --open`. With `--offline` it uses
a fictional fixture and never calls Claude (tests and `make check` do this, on `data/demo`).

Requirements: the [Claude Code](https://docs.claude.com/en/docs/claude-code) CLI on `PATH`, logged in with a
Claude subscription. A run takes a few minutes, mostly the web search.

## What goes into the brief

Built by `src/lumen/content/brief.py` from `data/serving/*.parquet` only.

| Key | From | Used for |
|---|---|---|
| `audience` | `market_size` (DANE) | Women 15–64 by age group: who to talk to |
| `studio_facts` | `bookings`, `retention_by_family` | Completed bookings, repeat rate, typical return days |
| `top_services` | `bookings` (last 180 days) | What clients already book |
| `push` | `service_profitability` | Services ranked by value per hour; names only, never amounts |
| `cross_sell_gaps` | `cross_sell` | "N of M lash clients never tried brows" |
| `clients_by_cycle` | `clients_by_status` | Due for a retouch, at risk, lapsed (counts) |
| `timing` | `bookings`, `month_part_effect` | Slow and busy weekdays, the pay-cycle effect, this week's part of the month |
| `upcoming` | `campaign_calendar` | Campaigns whose window opens in the next 6 weeks, with measured uplift |
| `satisfaction` | `satisfaction` | Average rating, only with 10 or more answers |
| `rules` | `brief.py` | Publishing rules the ideas must respect |

To change what the model sees, change `build_brief`; `tests/test_content.py` fails if a money or key column
name reaches it.

## What comes out

- `data/content/<week>/brief.json`, `trends.json`, `ideas.json`: kept for the monthly review.
- `data/reports/contenido_<week>.html`: in Spanish, with the active brand. Per idea: format and trend, the
  3-second hook, a shot list (shot, on-screen text, voice), service, audience, audio, call to action, day to
  publish and why (the data point and the trend behind it).

Both schemas are in `src/lumen/content/ideas.py` (`TRENDS_SCHEMA`, `IDEAS_SCHEMA`); the CLI rejects an answer
that does not match.

## Around Lumen

- **The human process** (who records, the weekly calendar, recording standards, the monthly review) lives in
  the studio's content handbook, outside this repository, because it is for the team and not code.
- **The booking app** records how each client heard of the studio, which is how a video is judged by the
  bookings it brings and not only by views. See `docs/content-workflow.md` in the booking app.

## Next steps

- Schedule it weekly (Monday morning) once Airflow is on (issue #9).
- Read the booking app's attribution into Lumen and add "bookings by source" to the brief and the review.
- Instagram insights (Graph API, business account) for reach and saves per video.
