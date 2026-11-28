# Subfeed: YouTube feed manager

A local-first web app that turns your YouTube subscriptions into one filterable feed, with
tags, a relevance score based on what you watch, a mood label, and a chat that answers
questions about your channels. Videos open on YouTube; nothing is downloaded.

## Run it

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), and Node 22 with pnpm (`corepack enable pnpm`).

```bash
cp .env.example .env   # add the Google OAuth client (optional, see below)
make install
make dev               # API on http://localhost:8000, UI on http://localhost:5173
```

Other targets: `make test`, `make lint`, `make typecheck`, `make gen-api` (regenerates the
frontend's API types from the backend's OpenAPI schema).

To run from the built UI on one port: `make build`, set `SUBFEED_FRONTEND_ORIGIN=http://localhost:8000`,
then `make backend`.

Data lives in `~/.local/share/subfeed` (SQLite database and, without an OS keyring, a `0600`
secrets file). Migrations run at startup.

## Getting your subscriptions in

- **Sign in with Google** (Settings): needs a Google Cloud "Desktop app" OAuth client with the
  `youtube.readonly` scope, set as `SUBFEED_GOOGLE_CLIENT_ID` / `SUBFEED_GOOGLE_CLIENT_SECRET`.
  The redirect URI is `http://localhost:8000/api/auth/callback`. In Testing mode Google ends
  sign-ins after 7 days; the header warns from day 5 and syncing pauses until you sign in again.
- **Without Google sign-in**: upload `subscriptions.csv` from Google Takeout. New uploads then
  come from RSS feeds (no quota), without durations or Shorts detection.
- **Watch history**: upload `watch-history.json` from Takeout so videos watched on your phone or
  TV count toward relevance.

## AI (optional)

Turn it on in Settings and save an Anthropic API key (stored write-only). It tags channels
once, and optionally individual videos with a mood label; the chat on the Channels screen uses
read-only database tools. Every request is estimated first and refused past the daily or
monthly budget you set; actual token counts show on the Usage screen. The app works fully
without AI.

## Layout

```
backend/app/   auth, youtube (client, quota guard, collector), channels, videos (feed, scoring),
               tags, watch, llm (provider interface, budget), classification, assistant (chat),
               jobs (runner, scheduler), security (host check, app token, secrets), usage
frontend/src/  features/feed, channels, usage, settings; api/ (generated types)
```

Not built yet (plan phase 9): popularity sorts, transcripts (low-confidence video
classifications are flagged for them), the browser extension, backup/export.
