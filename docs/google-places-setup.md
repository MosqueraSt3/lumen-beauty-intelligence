# Google Places API setup (free tier, safely)

Do this once. It takes about 15 minutes. Google requires a billing account even for free usage; the
limits below make an unexpected charge practically impossible.

1. **Project.** In https://console.cloud.google.com create a project, for example `lumen-studio`.
2. **Billing.** Link a billing account to the project. Review the current pricing and free monthly usage
   for "Text Search (Enterprise)" at https://developers.google.com/maps/billing-and-pricing/pricing.
   The census asks for rating and rating count, which places it in the Enterprise tier.
3. **Enable the APIs.** APIs & Services → Library → enable **Places API (New)** and **Maps Static API** (the
   competition map must be a Google map, ADR 0006).
4. **Budget alert.** Billing → Budgets & alerts → budget of USD 1 for the project, alerts at 50%, 90% and 100%.
5. **Quota cap.** APIs & Services → Enabled APIs & services → Places API (New) → Quotas & System Limits.
   Filter by "Text Search" (the exact quota name varies). If a per-day quota is listed, set it to 250;
   otherwise lower the per-minute one (for example to 60). A run uses at most 200
   (`LUMEN_PLACES_MAX_REQUESTS_PER_RUN`). The budget alert only warns; the quota is what stops calls.
6. **API key.** APIs & Services → Credentials → Create credentials → API key, then **Restrict key**:
   - API restrictions: only **Places API (New)** and **Maps Static API**.
   - Application restrictions: IP addresses, if your internet connection has a fixed IP.
7. **Local secret.** `cp .env.example .env` and paste the key into `LUMEN_GOOGLE_MAPS_API_KEY`.
   Never paste it anywhere else; `.env` is git-ignored and gitleaks blocks commits that contain keys.
8. **First run.**
   ```bash
   uv run lumen competition plan   # worst-case number of requests, calls nothing
   make competition                # live analysis; opens the report; keeps only place IDs
   ```
