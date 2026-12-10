# 0005 — Dashboard: Streamlit on a Parquet serving layer

- Status: accepted
- Date: 2026-12-09

## Context

The studio needs an interactive view of the marts (filters by period and service family, a competitor
map), and the project needs a dashboard that can later be shown in a portfolio with synthetic data.

Options considered:

- **Evidence (BI as code).** Its open-source workflow (`npm run dev/build`) is deprecated in the current
  template in favour of a proprietary CLI tied to its cloud product. Rejected: the project must stay free
  and fully open.
- **Observable Framework.** Static and elegant, but its last release was in March 2026. Rejected for
  maintenance risk.
- **Streamlit + Plotly.** Python like the rest of the stack, released monthly, common in data teams. Needs
  a small server instead of static hosting.

## Decision

- **Streamlit 1.67 with Plotly**, in its own dependency group (`dashboard`) so the Airflow image stays lean.
- The dashboard reads a **serving layer**: `lumen export serving` writes an allowlist of marts to Parquet in
  `data/serving/`, dropping client and staff keys. The dashboard never opens the warehouse file, so it does
  not depend on DuckDB's storage format and only sees what the allowlist exposes.
- Local and private by default: bound to 127.0.0.1 and Streamlit's usage statistics turned off.
- Pages render in tests (`streamlit.testing`) against the demo data in `make check`.

## Consequences

- Running it needs `make dashboard`; there is no static build.
- A public demo can run on Streamlit Community Cloud from synthetic data once the repository is public.
