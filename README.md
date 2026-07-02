# Recruit — Database Schema

PostgreSQL schema for **Recruit** (a LinkedIn + Handshake hybrid job-networking
platform), designed for Supabase (Postgres + Auth + Storage + Row Level
Security). This repository is scoped to the data model only — schema, RLS
policies, indexes, and seed data. App-level CRUD/business logic is built on
top of this in a later pass.

## Contents

```
supabase/
  migrations/     14 numbered SQL migrations, applied in order
  seed.sql        Demo data covering every table
docs/
  ERD.md                    Mermaid entity-relationship diagram
  DENORMALIZATION_NOTES.md  Every cached/denormalized field and why
  ASSUMPTIONS.md            Judgment calls made where the spec was ambiguous
```

## Applying the schema

### Option A — Supabase CLI

```bash
supabase link --project-ref <your-project-ref>
supabase db push          # applies every file in supabase/migrations/, in order
psql "$(supabase db url)" -f supabase/seed.sql
```

### Option B — Supabase SQL Editor

Paste and run each file in `supabase/migrations/` **in filename order**
(they're numbered), then run `supabase/seed.sql` last.

### Option C — Direct `psql`

```bash
for f in supabase/migrations/*.sql; do psql "$DATABASE_URL" -f "$f"; done
psql "$DATABASE_URL" -f supabase/seed.sql
```

The migrations are idempotent-ish where practical (`if not exists`,
`or replace`) but are not designed to be re-run against a database that
already has the tables — run once per environment.

## What's in the schema

- **Identity** — `profiles` (1:1 with `auth.users` via a signup trigger),
  `candidate_profiles`, `skills`/`candidate_skills`, `education_history`,
  `schools`, `school_admins`, `candidate_school_affiliations`, `companies`,
  `company_members`.
- **Jobs** — `jobs`, `job_school_targets`, `job_questions`, `applications`,
  `application_answers`, `saved_jobs`.
- **Social** — `posts`, `post_likes`, `post_comments`, `connections`,
  `company_follows`.
- **Messaging** — `conversations`, `conversation_participants`, `messages`.
- **Events** — `events`, `event_rsvps`.
- **Trust & safety** — `reports`, `moderation_actions`, plus
  `visibility_status` on `posts`/`jobs`.
- **Notifications** — `notifications`.
- **Recommendations** — `candidate_preferences`, `job_recommendations` (a
  cache table; scores are written by the backend recommendation service, not
  by clients).
- **Monetization** — `subscription_status`/`trial_ends_at` on
  `profiles`/`companies`, plus `feature_usage` for free-tier limit counting.

Every table has Row Level Security enabled with explicit policies (see the
migration files — nothing is left as "TODO: add RLS"). Full-text search uses
`tsvector` columns maintained by triggers (`profiles`, `jobs`, `companies`),
GIN-indexed, plus `pg_trgm` trigram indexes for fuzzy name/title matching.

Three Storage buckets are provisioned: `avatars` (public read, owner write),
`company-logos` (public read, company-manager write), `resumes` (private;
readable by the owning candidate or an employer with a matching application).

See `docs/DENORMALIZATION_NOTES.md` for cached/denormalized fields (e.g.
`posts.like_count`) and `docs/ASSUMPTIONS.md` for judgment calls made where
the product spec was ambiguous (e.g. how `school_admin` profiles are tied to
a specific school).

## Demo data

`supabase/seed.sql` populates 3 schools, 12 users across every role
(candidate/employer/school_admin/platform_admin), 3 companies, 8 jobs,
7 applications, 8 posts with likes/comments, connections, 2 conversations
with messages, 2 events, and sample recommendation/feature-usage rows.

All seeded users share the password `Password123!`. A few logins to try:

| Email | Role |
|---|---|
| `alice@example.com` | candidate (Stanford, several applications) |
| `grace@nimbuscloud.io` | employer (owner @ Nimbus Cloud) |
| `karen@stanford.edu` | school_admin (Stanford) |
| `priya@recruit.app` | platform_admin |

## Backend access pattern

The FastAPI backend is expected to connect directly to Postgres (service
role / superuser-equivalent connection) for anything RLS/Auth doesn't cover:
complex queries, background jobs, and the recommendation service that
populates `job_recommendations`. That connection bypasses RLS by design —
tables like `notifications`, `job_recommendations`, and `feature_usage` have
no client-facing write policies specifically because only the backend should
be able to write to them.

## Validating changes

Every migration in this repo was applied end-to-end against a real local
Postgres 16 instance (with a minimal stand-in for Supabase's `auth`/`storage`
schemas and roles) before being committed, including the seed script and a
round of RLS enforcement checks (cross-user isolation, self-role-escalation
attempts, school-targeted job visibility). If you modify a migration, re-run
the full chain rather than trusting a single file in isolation — several bugs
here only showed up when files were applied in sequence (forward references,
policy evaluation order, RLS recursion).
