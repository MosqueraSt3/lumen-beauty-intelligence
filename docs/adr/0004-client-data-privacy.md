# 0004 — Client data: read-only, column-level grants and pseudonymisation

- Status: accepted
- Date: 2026-12-09

## Context

Phase 4 reads the studio's booking app (PostgreSQL). Its `users` table holds names, emails, phones, birth
dates and password hashes; bookings and client notes hold free text that can mention health details. This
is personal data under Colombia's Ley 1581 de 2012. Lumen only needs to know *that* a client came back,
not *who* she is.

## Decision

Three independent layers, so a bug in one cannot leak personal data:

1. **The database enforces it.** Lumen connects as `lumen_reader`, a role with `default_transaction_read_only`
   and column-level `SELECT` grants only on non-personal columns (`scripts/postgres/create_reader_role.sql`).
   It cannot read names, contacts, birth dates, hashes, notes or cancellation reasons, and new tables or
   columns are not granted automatically.
2. **The code lists every column.** Each extraction query names its columns; a test fails if a query selects
   `*` or a known personal column.
3. **IDs are pseudonymised before storage.** Client and staff IDs become `HMAC-SHA256(key, id)[:20]` before
   any file is written. The key lives only in `.env`. Raw files and the warehouse never hold an ID that
   points back to a person in the app.

Birth dates were considered for age bands but are not read at all: very few clients had one.

## Consequences

- Reports show counts and segments, never people. To act on a segment (for example, clients due for a
  refill), the studio looks the clients up in its own app.
- Re-identifying a key requires the key in `.env` and admin access to the app; neither leaves the studio.
- ADR 0008 adds the studio's finances (amounts and percentages only) to the grants.
- Tests, CI and demos use synthetic bookings (`scripts/generate_synthetic_bookings.py`), never real data.
