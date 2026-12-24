# 0010 — Marketing sources: aggregates only

- Status: accepted
- Date: 2026-12-21

## Context

The studio wants to know which channel brings clients, which content works and how people find it on
Google. The numbers live in Umami (landing page), Search Console, Google Business Profile, Instagram,
Facebook and TikTok. The link to bookings is the booking app's "Cómo nos conoció" (`booking_source`).

## Decision

- Every marketing source keeps **daily or per-post counts only**: visits, referrers, clicks, reach, views,
  queries. Never the identity of a visitor, follower or commenter, nor the text of a comment.
- Credentials (tokens, share links) live in `.env`, never in git, and never in a log or report.
- **Umami** (free plan, no API key): read through the landing page's **share link**, which grants a read-only
  token for what the shared page shows. Per-session endpoints are not called. Query strings keep only their
  `utm_*` labels; click IDs (`fbclid`, `gclid`) are dropped because they identify one click.
- **Search Console**: the owner's Google account (a Restricted user of the studio's properties) through an OAuth
  desktop client of the Lumen Google Cloud project, read-only scope, in production so the refresh token does not
  expire. Client and token live in `secrets/` (git-ignored). A service account was tried first: Search Console
  would not accept it as a user. Every visible property is read: the website and the Instagram and TikTok
  creator profiles. Queries are Google's aggregates; it already leaves out rare ones.
- **Google Business Profile**: API access approved by Google for the Lumen project (December 2026). The
  studio's own Google account, which manages the profile, authorised the same OAuth client once; its refresh
  token is `secrets/google-business-token.json`. Google offers only the `business.manage` scope, so read-only is
  enforced by Lumen: it only calls `GET` endpoints. Read: daily views on Maps and Search and actions (calls,
  directions, website clicks, chats, bookings); monthly search terms (rare ones come as a lower bound); and
  reviews from the Reviews API (v1alpha) reduced to id, stars and dates. The reviewer and the review text are
  dropped in the extractor and never reach the raw files.
- **Instagram**: the studio's professional account has no Facebook Page, and Meta no longer offers the
  "Instagram Login" setup to new apps (late 2026), so Lumen uses the Instagram API with Unified Login. The Meta
  app of the studio stays in development mode inside the studio's business portfolio (Standard Access is enough
  for an account the app's own people manage; no App Review). Its configuration asks for `instagram_basic` and
  `instagram_manage_insights`; Meta adds `instagram_manage_messages` as required and it cannot be removed, so
  Lumen never calls a messaging endpoint. The token is a system-user token that does not expire, in
  `secrets/instagram-token.txt`. Read on `graph.facebook.com`: daily account counts (two years kept by Meta),
  the profile counts, every post's lifetime counts plus the stories live at the run, and follower
  demographics (age, gender, city, country). Who follows, likes, comments or writes is never asked for, and
  captions are not kept. Stories last 24 hours, so a story published and gone between two nightly runs is
  missed.
- Each run rereads the last days (default 90, as far as Umami's retention allows); the raw files stay
  immutable and staging keeps the newest reading of each day.
- If an official API is slow to approve, a manual export goes to `data/inbox/<source>/` and is read by the
  same staging. A third-party connector (for example Composio) is only a fallback, and only once the studio
  accepts that its tokens pass through that third party.

## Consequences

- Umami's share page is not a documented API: if Umami changes it, `lumen umami extract` fails loudly and
  needs a fix; the paid plan's API key is the alternative.
- Channel analysis is only as good as the habit of recording "Cómo nos conoció" on every first booking.
