# 0008 — Studio finances: amounts and percentages only

- Status: accepted
- Date: 2026-12-10

## Context

Phase 4 measures which services leave the most money per hour. That needs more than booking prices: the
staff commission, the fixed expenses and the share the studio sets aside to restock supplies. The booking
app already keeps them per fortnight (*quincena*): daily income per staff member, fixed expenses, and the
percentages for savings, reinvestment and supplies. Supply purchases themselves live in a separate
inventory spreadsheet, and the supplies used per service vary too much from client to client to cost a
service from a fixed recipe.

Finances are not personal data, but they are the studio's most sensitive business data, and two fields can
name people: an expense's name (for example a person who is paid) and free-text report notes.

## Decision

- `lumen_reader` gets column-level `SELECT` on `financial_reports` (period), `daily_incomes` (date, amount,
  staff), `report_expenses` (**amount only**, not the name), `report_configs` (the percentages and the
  supplies fund) and `staff.commission_pct`. Report notes and owner withdrawals are not granted.
- Staff IDs in `daily_incomes` are pseudonymised like everywhere else (ADR 0004).
- Supplies are costed with the studio's own rule: the supplies allocation of each fortnight is spread over
  that fortnight's bookings in proportion to their revenue. Fixed expenses are spread by booked hours.
- Real finances never reach the public repository or the public demo: tests and the demo use synthetic
  fortnights generated with the synthetic bookings.

## Consequences

- Margin per service and per hour, and the supplies fund over time, come from data the studio already
  records; no new form to fill in.
- Supply cost per service is an average by revenue, not per area: a service that uses more supplies than its
  price suggests looks better than it is. When the inventory spreadsheet keeps a purchase history, the actual
  spend per area can replace the allocation.
- This widens the grants of ADR 0004 for business data only; personal columns stay closed.
