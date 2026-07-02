# Recruit — Entity Relationship Diagram

High-level relationships between the major tables. Columns are omitted except
where they clarify a relationship; see the migrations in `supabase/migrations/`
for full column definitions.

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "id"
    PROFILES ||--o| CANDIDATE_PROFILES : "id"
    CANDIDATE_PROFILES ||--o{ CANDIDATE_SKILLS : has
    SKILLS ||--o{ CANDIDATE_SKILLS : tagged
    CANDIDATE_PROFILES ||--o{ EDUCATION_HISTORY : has
    SCHOOLS ||--o{ EDUCATION_HISTORY : "attended (optional)"
    CANDIDATE_PROFILES ||--o{ CANDIDATE_SCHOOL_AFFILIATIONS : claims
    SCHOOLS ||--o{ CANDIDATE_SCHOOL_AFFILIATIONS : verifies
    SCHOOLS ||--o{ SCHOOL_ADMINS : "managed by"
    PROFILES ||--o{ SCHOOL_ADMINS : administers

    PROFILES ||--o{ COMPANIES : creates
    COMPANIES ||--o{ COMPANY_MEMBERS : has
    PROFILES ||--o{ COMPANY_MEMBERS : "belongs to"

    COMPANIES ||--o{ JOBS : posts
    JOBS ||--o{ JOB_SCHOOL_TARGETS : "targets (optional)"
    SCHOOLS ||--o{ JOB_SCHOOL_TARGETS : "targeted by"
    JOBS ||--o{ JOB_QUESTIONS : defines
    JOBS ||--o{ APPLICATIONS : receives
    CANDIDATE_PROFILES ||--o{ APPLICATIONS : submits
    APPLICATIONS ||--o{ APPLICATION_ANSWERS : contains
    JOB_QUESTIONS ||--o{ APPLICATION_ANSWERS : answered_by
    CANDIDATE_PROFILES ||--o{ SAVED_JOBS : bookmarks
    JOBS ||--o{ SAVED_JOBS : "saved by"

    PROFILES ||--o{ POSTS : authors
    COMPANIES ||--o{ POSTS : "posted as (optional)"
    POSTS ||--o{ POST_LIKES : receives
    POSTS ||--o{ POST_COMMENTS : receives
    PROFILES ||--o{ CONNECTIONS : requests
    PROFILES ||--o{ COMPANY_FOLLOWS : follows
    COMPANIES ||--o{ COMPANY_FOLLOWS : "followed by"

    CONVERSATIONS ||--o{ CONVERSATION_PARTICIPANTS : has
    PROFILES ||--o{ CONVERSATION_PARTICIPANTS : joins
    CONVERSATIONS ||--o{ MESSAGES : contains
    PROFILES ||--o{ MESSAGES : sends

    COMPANIES ||--o{ EVENTS : "hosts (optional)"
    SCHOOLS ||--o{ EVENTS : "hosts (optional)"
    EVENTS ||--o{ EVENT_RSVPS : receives
    PROFILES ||--o{ EVENT_RSVPS : rsvps

    PROFILES ||--o{ REPORTS : files
    PROFILES ||--o{ MODERATION_ACTIONS : "actioned by (admin)"
    PROFILES ||--o{ NOTIFICATIONS : receives

    CANDIDATE_PROFILES ||--o| CANDIDATE_PREFERENCES : sets
    CANDIDATE_PROFILES ||--o{ JOB_RECOMMENDATIONS : "scored for"
    JOBS ||--o{ JOB_RECOMMENDATIONS : "recommended in"

    PROFILES ||--o{ FEATURE_USAGE : "tracked (optional)"
    COMPANIES ||--o{ FEATURE_USAGE : "tracked (optional)"
```

## Notes on relationships that aren't plain foreign keys

- **`posts.author_profile_id` + `posts.company_id`** — every post has a human
  author; `company_id` is only set when posted "as" the company page, and
  requires the author to be a member of that company. Not a polymorphic
  author reference.
- **`events.company_id` + `events.school_id`** — mutually exclusive via a
  `CHECK` constraint (exactly one must be set), modeling "hosted by a company
  OR a school" without a generic `host_type`/`host_id` pair.
- **`reports.target_id` / `moderation_actions.target_id`** — genuinely
  polymorphic (post/job/message/profile/comment), so there is no enforced FK;
  `target_type` + `target_id` are interpreted by the application.
- **`education_history.school_id`** — nullable; falls back to free-text
  `school_name` for institutions outside the `schools` directory.
