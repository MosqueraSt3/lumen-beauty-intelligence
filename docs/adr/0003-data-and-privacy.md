# 0003 — Data stays out of git; client data is personal data

- Status: accepted
- Date: 2026-12-09

## Context

The code may become public as a portfolio piece. The data and its conclusions are a competitive asset of
the studio, and client data (phase 4) is personal data under Colombia's Ley 1581 de 2012.

## Decision

- `data/`, `.env` and dbt artifacts are git-ignored. Secrets live only in `.env`; gitleaks runs on every
  commit and in CI.
- Collect the minimum: no phone numbers, and no reviewer names when reviews arrive in phase 3.
- Tests and demos use a fictional fixture, kept in `data/demo`, never mixed with real data (a dbt test
  enforces it).
- Client data from the booking system stays local, is pseudonymised in the warehouse, and public examples
  use synthetic data only.

## Consequences

- The repository can be published without exposing the studio's market position or anyone's data.
- Results are shared through reports generated locally, not through the repository.
