# 0007 — One codebase, a public and a private deployment

- Status: accepted
- Date: 2026-12-10

## Context

Lumen is the studio's working tool and the author's public portfolio piece. The studio's deployment needs
its real data and its own visual identity; the public one must show neither, yet both should run the same
code so the portfolio is the real system, not a copy that drifts.

## Decision

- **Same code in both repositories.** The private repository keeps the full history; the public one is
  published from it with a fresh history.
- **The brand is configuration.** Reports, dashboard charts and the static map take colours, fonts, logo
  and byline from a TOML file. `config/brand.toml`, tracked, is the author's brand and the public default.
  The studio's deployment sets `LUMEN_BRAND_FILE` to a git-ignored `config/*.local.toml` and overrides
  the dashboard theme with `STREAMLIT_THEME_*` variables in `.env`.
- **The public demo runs on synthetic data** bundled in `dashboard/demo` (a serving layer built from the
  fictional fixtures). With no local data and no `LUMEN_DATA_DIR`, the dashboard falls back to it and
  labels it as demonstration data.
- Data stays out of git in both deployments (ADR 0003).

## Consequences

- Nothing in the tracked tree identifies the studio: not its name, data, place IDs or brand.
- A brand file is validated on load (every colour `#rrggbb`, five series colours), so a broken private
  file fails loudly instead of rendering a half-styled report.
- Publishing a new public version is a snapshot of the private `main`, after an audit for names and data.
