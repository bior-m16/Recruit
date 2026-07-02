# Denormalization & caching decisions

Everywhere the schema trades strict normalization for read performance, and why.

| Column | Maintained by | Why |
|---|---|---|
| `posts.like_count` | trigger on `post_likes` insert/delete | Feed rendering needs like counts on every post, every load. Counting `post_likes` per row on each feed query would mean N COUNT(*) subqueries per page. |
| `posts.comment_count` | trigger on `post_comments` insert/delete | Same reasoning as `like_count`. |
| `jobs.applicant_count` | trigger on `applications` insert/delete | Job cards and the employer job list show "N applicants" constantly; this avoids a join+count against `applications` for every job in every listing. |
| `jobs.view_count` | **not** trigger-maintained in this pass | Intended to be incremented by the app/edge function on job-detail views. View events are high-frequency and analytics-like; adding a normalized `job_views` table for an MVP wasn't judged worth the write volume — call this out if view analytics (unique viewers, time series) becomes a real feature later. |
| `conversations.last_message_at` | trigger on `messages` insert | The inbox list sorts/filters conversations by recency; without this, every inbox load needs a correlated subquery (`max(sent_at)`) against `messages` per conversation. |
| `profiles.email` | copied from `auth.users.email` at signup (`handle_new_user` trigger) | Supabase clients can't join across schemas into `auth.*` via PostgREST, and the backend shouldn't need a second query against `auth.users` just to display/search an email that rarely changes. |
| `profiles.search_vector`, `jobs.search_vector`, `companies.search_vector` | trigger on relevant column changes | Not "denormalization" in the row-count sense, but a materialized index input: `to_tsvector(regconfig, text)` is `STABLE`, not `IMMUTABLE`, so Postgres rejects it in a `GENERATED ALWAYS AS ... STORED` column. A `BEFORE INSERT OR UPDATE` trigger is the standard workaround. |

## Deliberately *not* cached

- **`connections` / follower counts** (e.g. no `connection_count` on `profiles`,
  no `follower_count` on `companies`). These are cheap, indexed `COUNT(*)`
  queries and are viewed far less often (profile page load) than the feed is
  rendered. The write-amplification of a trigger on every connect/follow
  wasn't judged worth it yet — a clear first candidate if profile pages
  become a hot path.
- **`applications` status history**. Only `status` + `status_updated_at` are
  kept (not a full audit trail of every transition). If a "timeline" view of
  an application's history becomes a requirement, that's an additive
  `application_status_events` table, not a schema break.

## Normalized on purpose (resisted the urge to flatten)

- **`skills` / `candidate_skills`** — modeled as a reference table + join
  table rather than a `text[]` column on `candidate_profiles`, specifically so
  the recommendation service can match/aggregate on `skill_id` (e.g. "jobs
  requiring 3+ of a candidate's skills") instead of fuzzy-matching free text.
- **`education_history`** — a candidate can have multiple entries (undergrad +
  grad, transfers), so it's a join table, not flat columns on
  `candidate_profiles`.
