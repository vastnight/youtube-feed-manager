# Subfeed: YouTube feed manager
Youtube is known for not having good filters or an easy to navigate feed, especially when you're subscribed to hundreds of youtube channels. you end up missing interesting content, you have no way to filter by topics or "mood", and you can easily forget about relevant creators if they haven't been active for a while.

This repo aims to solve this small issue by providing a local web app that turns your YouTube subscriptions into one filterable feed, with
tags, a relevance score based on what you watch, a mood label, and a chat that answers
questions about channels you're subscribed to. Videos open on YouTube; nothing is downloaded.

## Features

- **One feed** of your subscriptions, filtered with tag chips, Videos/Shorts, date, mood and
  "unwatched only"; grid, list and compact layouts.
- **Open one or many videos** on YouTube; opening counts as watched (with undo).
- **Channels screen**: search, sorts, and views for *Missed* (channels you used to watch),
  *Gone quiet* and *New uploads*.
- **Tags** on channels (AI-proposed, easy to correct) and videos; rename, merge, delete.
- **Match score** from your own watch history, with a "why" on hover.
- **Mood label** (light / neutral / heavy) to skip heavy videos when you want.
- **Chat** about your channels ("which cooking channel did I watch most last spring?").
- **Takeout import** for subscriptions and watch history; works without Google sign-in too.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (sync), SQLite (WAL + FTS5),
  Alembic, httpx, APScheduler, Anthropic Python SDK.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, types generated
  from the API's OpenAPI schema.
- **Tooling:** uv, npm, ruff, mypy, pytest, Vitest, GitHub Actions.

## Quotas and costs

- **YouTube quota** (10,000 free units/day): every API call goes through one client that checks
  limits first and logs units. Syncing is manual (the Sync button) and stops at a hard limit
  (9,000, configurable). New uploads come from RSS feeds (0 units); `search.list` (100 units) is
  never used. On `quotaExceeded`, syncing pauses until the Pacific-midnight reset.
- **AI spend**: each request is estimated before sending and refused if it would cross your
  daily or monthly budget (checked server-side). Real token counts are logged; the Usage screen
  shows spend against budget. Costs stay low with the cheapest model by default, batching (~20
  items per request), a cached prompt prefix, results cached per video, Shorts skipped by
  default, and a dry-run mode. Bulk re-runs show an estimate and ask first.
- **Failures**: repeated provider errors pause AI for an hour; a bad key or billing problem
  pauses it until fixed. The app keeps working without AI.

## Run it

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), and Node 22 with npm.

```bash
cp .env.example .env   # add the Google OAuth client (optional, see below)
make install
make dev               # API on http://localhost:8000, UI on http://localhost:5173
```

With a local model (Ollama) for AI without an API key, or as a free fallback:
`make dev LOCAL=ollama` starts Ollama if needed and pulls `qwen3:4b` (another one:
`OLLAMA_MODEL=gemma3:4b`). Then in Settings pick "Local model only", or keep Anthropic and turn
on "Fall back to a local model".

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
