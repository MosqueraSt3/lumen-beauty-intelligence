# 0009 — Weekly content ideas with an LLM, from aggregates only

- Status: accepted
- Date: 2026-12-12

## Context

The studio's short videos (Instagram Reels, WhatsApp status) were planned by feel. Lumen already knows who to
talk to (DANE population by age), what to push (value per hour, cross-sell gaps), when (slow weekdays, the
fortnight pay cycle, campaign dates with their measured uplift) and how many clients are due or lapsed. What
it does not know is what is working on social media this week. Trends change weekly and live on the open
web, and turning trends plus data into a hook and a shot list is language work.

This is the first time Lumen sends anything to an external model, and the first step whose output is not
deterministic.

## Decision

- `lumen content ideas` builds a **brief** from the serving layer (ADR 0005) only: counts, rates, rankings,
  day names and dates. No client or staff keys and **no money**: margins rank services inside Lumen and only
  the ranking leaves (ADR 0008). A test fails if a money or key column name reaches the brief.
- Claude is called through the **Claude Code CLI in headless mode** (`claude -p`) on the owner's existing
  subscription: no API key in Lumen and no per-call cost. Two calls: trends with `WebSearch`/`WebFetch` only,
  then ideas with no tools at all. Both answers are validated against a JSON Schema by the CLI; the session
  runs in an empty temp dir, with no MCP servers and no saved session.
- The publishing rules (consent for faces, no client data, no money, no medical claims, no competitors,
  business-safe audio) travel inside every brief, so the model sees them with the data.
- Brief, trends and ideas are kept as JSON in `data/content/<week>/` (git-ignored) for the monthly review;
  the report is `data/reports/contenido_<week>.html`. Trends are the model's summaries of public web pages
  with their URLs, not copies of the pages.
- Tests and `make check` use `--offline`, which reads a fictional fixture and never starts the CLI.
- Not scheduled yet: it runs on demand (`make content`). Scheduling waits for Airflow being on (issue #9).

## Consequences

- Every week: five ideas with a hook, a shot list, the day to publish and the data behind them, for zero
  marginal cost. A person always picks, records and publishes: ideas are proposals, never auto-posted.
- The ideas depend on the model and on what the web search finds; two runs give different ideas. Saving the
  inputs next to the outputs makes each week's ideas explainable afterwards.
- Aggregates of the studio's bookings leave the machine, to Anthropic, under the owner's account terms. If
  that changes, the brief is the single place to cut.
- The CLI's flags are an external contract: a breaking change in Claude Code shows up as a `ClaudeError`, not
  as wrong data, because the answer must pass the schema.
- Measuring which videos bring bookings needs the booking app to record how each client heard of the studio;
  that is tracked in the booking app, not here.
