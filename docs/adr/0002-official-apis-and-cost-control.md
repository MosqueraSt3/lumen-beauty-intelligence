# 0002 — Official APIs only, with hard cost limits

- Status: accepted; storage of Google Places content superseded by ADR 0006
- Date: 2026-12-09

## Context

Competitor data could be scraped from Google Maps or Instagram, but that breaks their terms of service and
breaks often. Paid APIs, on the other hand, can produce surprise bills.

## Decision

- Use only official APIs within their terms (Google Places API (New) for the census).
- Request only the fields used (field mask), which also sets the billing tier.
- Every run has a hard request budget (`LUMEN_PLACES_MAX_REQUESTS_PER_RUN`). Retries count against it.
- The census runs monthly, and its Airflow task never retries automatically.
- A test fails if the configured queries and grid could exceed the default budget.
- In Google Cloud: a daily quota on the API and a budget alert (see `docs/google-places-setup.md`).

## Consequences

- Usage stays within the free monthly allowance; a mistake costs at most one run's budget.
- Text Search returns at most 60 places per query and area, so the city is swept in tiles. A very dense
  tile can still hide places; raising the grid resolution is a config change, checked by the budget test.
