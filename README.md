# Recruit

**Recruit** is a LinkedIn + Handshake hybrid: a professional social network purpose-built around
hiring — especially early-career and internship hiring — but open to any job seeker. Employers
post jobs and run an applicant pipeline; candidates build profiles, network, post content, and
apply; schools optionally verify their students; an AI layer matches candidates to jobs and is
always one click away as a chat assistant.

Full-stack: **FastAPI (Python) + PostgreSQL/Supabase schema + React (JS) + WebSockets**.

## Quick start (local dev)

Prereqs: Python 3.11+, Node 18+, PostgreSQL 14+ (a local cluster where
`sudo -u postgres psql` works), optional Redis.

```bash
# 1. Database: creates recruit_dev with full schema + demo data
./scripts/setup_db.sh recruit_dev --seed

# 2. Backend (http://localhost:8000, API docs at /docs)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # then set RECRUIT_DEV_MODE=true for local dev
RECRUIT_DEV_MODE=true .venv/bin/uvicorn app.main:app --reload --port 8000

# 3. Frontend (http://localhost:5173, proxies /api and /ws to the backend)
cd frontend
npm install
npm run dev
```

**Demo logins** (all use password `Password123!`):

| Email | Role |
|---|---|
| `alice@example.com` | Candidate (Stanford; applications, connections, messages) |
| `brian@example.com` | Candidate (Berkeley) |
| `grace@nimbuscloud.io` | Employer (owner @ Nimbus Cloud — verified, premium) |
| `isabel@vertexrobotics.io` | Employer (owner @ Vertex Robotics — pending verification, free tier) |
| `karen@stanford.edu` | School admin (Stanford) |
| `priya@recruit.app` | Platform admin |

**Tests** (schema is rebuilt into a `recruit_test` DB automatically):

```bash
cd backend && .venv/bin/pytest
```

## Environment variables

All backend settings live in `backend/app/config.py` and are overridable via env vars prefixed
`RECRUIT_` (or a `backend/.env` file):

| Variable | Default | Purpose |
|---|---|---|
| `RECRUIT_DATABASE_URL` | `postgresql://recruit_app:recruit_app@127.0.0.1:5432/recruit_dev` | Postgres connection |
| `RECRUIT_JWT_SECRET` | `dev-secret-change-me` | **Change in production** |
| `RECRUIT_ACCESS_TOKEN_MINUTES` / `RECRUIT_REFRESH_TOKEN_DAYS` | 30 / 14 | Token lifetimes |
| `RECRUIT_REDIS_URL` | `redis://127.0.0.1:6379/0` | Search cache (falls back to in-memory if Redis is down) |
| `RECRUIT_UPLOAD_DIR` | `uploads` | Local file storage root |
| `RECRUIT_FRONTEND_ORIGIN` | `http://localhost:5173` | CORS + email links |
| `RECRUIT_TRIAL_DAYS` | 3 | Free-trial length |
| `RECRUIT_FREE_APPLICATIONS_PER_MONTH` | 10 | Free-tier cap |
| `RECRUIT_FREE_SAVED_SEARCHES` | 3 | Free-tier cap |
| `RECRUIT_FREE_ACTIVE_JOB_POSTINGS` | 2 | Free-tier cap per company |
| `RECRUIT_DEV_MODE` | `false` | `true` exposes email-verification and password-reset tokens + `/api/dev/outbox`; set it for local dev, never in production |
| `RESEND_API_KEY` | *(empty)* | Real email delivery via Resend; empty = outbox-only (admin-readable at `/api/admin/outbox`) |
| `RECRUIT_PASSWORD_RESET_MINUTES` | `60` | How long a forgot-password link stays valid |
| `EMAIL_FROM` | `Recruit <onboarding@resend.dev>` | Sender address (must be Resend-verified for real recipients) |
| `ANTHROPIC_API_KEY` | *(empty)* | Runs the ✨ assistant on Claude with tool access; empty = built-in rules assistant |
| `RECRUIT_ASSISTANT_MODEL` / `RECRUIT_ASSISTANT_EFFORT` | `claude-opus-5-5` / `low` | Claude model and effort level for the assistant |
| `RECRUIT_BACKGROUND_JOBS_ENABLED` | `true` | Digest, saved-search alert and event reminder loops |

## Architecture

```
frontend/            React 18 + Vite, plain JS. One CSS design system (src/styles.css),
  src/api.js           fetch wrapper w/ auto token refresh + 402→upgrade-sheet interception
  src/ws.jsx           single WebSocket (messages, receipts, typing, notifications)
  src/pages/           ~20 route components incl. role dashboards + AI assistant dock

backend/app/
  routers/           one router per domain (auth, jobs, applications, posts, messaging, …)
  services/
    recommendation_service/   ← isolated AI layer: engine.py (scoring), assistant.py
                                (chat intents), digests.py (tier-aware alert loops).
                                Swap engine.py for embeddings/LLM without touching routers.
    feature_gate.py  all monetization checks funnel through here (see below)
    storage.py       storage interface; local-disk impl, path-compatible with Supabase buckets
    cache.py         Redis with silent in-memory fallback
    moderation.py    spam heuristics + auto-limit
    notifications.py in-app + WebSocket push + email (dev outbox)
  ws.py              connection manager (multi-tab aware)

supabase/migrations/ 15 ordered SQL migrations: full schema, RLS policies on every table,
                     tsvector/GIN + pg_trgm indexes, counter-cache triggers, storage policies
supabase/seed.sql    rich cross-referenced demo data
scripts/             local Postgres bootstrap (stand-in for hosted Supabase auth/storage)
docs/                ERD (Mermaid), denormalization notes, assumptions log
```

**Why FastAPI:** async-first (WebSockets, asyncpg connection pooling, background digest loops
in the same process), pydantic validation at the edge, and OpenAPI docs for free at `/docs` —
Django's ORM/admin add little here since the schema is SQL-first, and Flask would need bolt-ons
for async, validation, and WS.

**Auth model:** JWT access (30 min) + refresh (14 d) tokens, bcrypt password hashing, email
verification required before login, RBAC via role checks (candidate / employer / school_admin /
platform_admin) plus per-company membership roles (owner / recruiter / member). Users live in
`auth.users` (Supabase-compatible); a trigger provisions `public.profiles`. Rate limiting on
auth, messaging, uploads, and report endpoints.

**Search:** Postgres FTS (`tsvector` + GIN) with `pg_trgm` trigram fallback for fuzzy/typo
matching, short-TTL Redis caching of query results, and debounced search-as-you-type on the
frontend. *Future upgrade path:* past roughly hundreds of thousands of active listings — or if
Algolia-style instant search becomes a product requirement — migrate to Typesense/Meilisearch
(lighter to operate than Elasticsearch); the search router is the single integration point.

**Real-time:** one WebSocket per client (`/ws?token=…`) carrying new messages, read receipts,
typing indicators, and notification pushes. Offline recipients get an in-app notification +
email instead.

**Monetization:** every new account starts a 3-day full-access trial (`subscription_status =
'trial'`, `trial_ends_at`). `effective_tier()` lazily maps stored status → premium/free, so trial
expiry needs no cron. Every gated feature calls `services/feature_gate.py`; free-tier caps are
counted in the `feature_usage` table. Wiring up Stripe later = a webhook that flips
`subscription_status` — no endpoint changes. Until then, the platform-admin dashboard has a
per-user plan toggle, and "Upgrade" is an explicit placeholder screen.

**Trust & safety:** any user can report posts/jobs/messages/profiles/comments and block users.
Content crossing the flag threshold (default 3, admin-configurable in `app_settings`) or
tripping spam heuristics (keyword list, link-shortener/many-link patterns, duplicate
mass-posting) is auto-**limited in reach** — hidden from feed and search but not deleted — and
queued for human review. Admins approve (restore) / reject (remove + notify poster) / escalate
(suspend account); every action is logged in `moderation_actions` with admin id + timestamp.
Posters are only notified after a human decision.

**AI recommendations:** v1 is a transparent weighted scorer (skills overlap, desired-role
keywords vs title, location/remote fit, employment type, industry, salary, behavioral history,
recency) cached in `job_recommendations`. The assistant chat runs on Claude when
`ANTHROPIC_API_KEY` is set: a tool-calling loop (`recommendation_service/llm.py`) over the same
data (job search with filters, recommendations, application status, profile advice, events,
premium info), every tool scoped server-side to the signed-in user. Without a key, or if the
Claude call fails, it falls back to the rules-based intent router in `assistant.py`. Digest loops send near-real-time match alerts to premium users and weekly ones to
free users, plus saved-search alerts — all through the notification/email pipeline.

## Deliberate v1 simplifications

Documented per the "tell me what you simplified" rule:

1. **Payments are stubbed** (per spec): the Upgrade button explains billing isn't live; a
   platform admin can flip any account's plan from the admin dashboard.
2. **Post "share"** copies a permalink to the clipboard rather than creating a repost object
   (no `shared_post_id` column yet); images-in-posts are supported by the schema
   (`media_urls`) but the composer is text-first.
3. **Assistant is rules-based, no external LLM** (explicitly allowed by spec). The
   `recommendation_service` boundary is where an LLM/tool-calling loop would slot in.
4. **Messaging is 1:1** (schema supports groups via `conversation_participants`; UI doesn't
   expose group creation). Read receipts are per-conversation (`last_read_at`) which is the
   group-scalable model.
5. **Email delivery is a dev outbox** (`/api/dev/outbox` + logs) behind a one-function send
   interface — swap in SES/Resend/Postmark without touching callers.
6. **Employer verification documents** are a free-text note + optional doc URLs; a real
   document-upload review flow would reuse the existing storage service.
7. **Event reminders** run as a background loop (`services/event_reminders.py`): attendees who
   RSVP'd going or interested get an in-app + email reminder about an hour before start
   (`RECRUIT_EVENT_REMINDER_LEAD_SECONDS`). Rescheduling an event re-arms its reminder.
8. **Single-process rate limiting / WS fan-out** — in-memory, correct for one worker; move to
   Redis pub/sub + Redis rate-limit store when scaling to multiple workers (interfaces are
   already isolated).
9. **In local dev the backend connects as a superuser dev role** (stands in for Supabase's
   service key) and RLS is enforced at the API layer; the schema's RLS policies are still
   applied and were verified separately for direct Supabase-client access patterns.

## Schema documentation

- `docs/ERD.md` — Mermaid entity-relationship diagram
- `docs/DENORMALIZATION_NOTES.md` — every cached/denormalized field and why
- `docs/ASSUMPTIONS.md` — judgment calls where the spec was ambiguous

## Deployment

See **`docs/DEPLOYMENT.md`** for the full closed-beta deployment guide: Supabase (pooler
connection string), Railway backend (Dockerfile included), Vercel frontend
(`VITE_API_BASE`), Resend email setup, and the pre-launch checklist. Highlights:

- The app **refuses to start** in non-dev mode with the default JWT secret — set
  `RECRUIT_JWT_SECRET` to a strong random value.
- Emails deliver via Resend when `RESEND_API_KEY` is set; otherwise they're admin-readable
  at `/api/admin/outbox` (beta-only workaround).
- `npm run build` produces the static frontend (`frontend/dist/`) for any static host/CDN.
