"""v1 matching engine: transparent, tunable keyword/attribute scoring.

Signal sources per candidate:
  - skills (candidate_skills -> skills.name)
  - stated preferences (candidate_preferences)
  - behavioral history: titles of jobs they applied to or saved
Each open job gets a weighted score in [0, 1]; the top N are cached in
public.job_recommendations so feed/digest reads never recompute.
"""
import re
from datetime import datetime, timezone

from ... import db

TOP_N = 20
_WORD = re.compile(r"[a-z0-9+#.]{2,}")
_STOP = {
    "and", "or", "the", "for", "with", "our", "your", "you", "we", "to", "of",
    "in", "on", "at", "an", "a", "is", "are", "be", "as", "by", "will", "this",
}


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {t for t in _WORD.findall(text.lower()) if t not in _STOP}


def _score_job(job: dict, profile: dict) -> tuple[float, list[str]]:
    """Returns (score 0..1, reasons). Weights sum to 1.0."""
    score = 0.0
    reasons = []
    job_text = _tokens(f"{job['title']} {job['description']} {job.get('qualifications') or ''}")
    title_tokens = _tokens(job["title"])

    # Skills overlap (0.30)
    skills = profile["skills"]
    matched_skills = [s for s in skills if _tokens(s) & job_text]
    if skills:
        skill_component = min(len(matched_skills) / max(len(skills), 3), 1.0)
        score += 0.30 * skill_component
        if matched_skills:
            reasons.append("matches your skills: " + ", ".join(matched_skills[:3]))

    # Desired role keywords vs title (0.25)
    role_tokens = set()
    for role in profile["prefs"].get("desired_roles") or []:
        role_tokens |= _tokens(role)
    if role_tokens:
        overlap = role_tokens & title_tokens
        if overlap:
            score += 0.25 * min(len(overlap) / 2, 1.0)
            reasons.append("similar to roles you're looking for")

    # Location / remote (0.15)
    prefs = profile["prefs"]
    loc_ok = False
    if prefs.get("remote_ok") and job["work_mode"] == "remote":
        loc_ok = True
    for loc in prefs.get("desired_locations") or []:
        loc_l = loc.lower()
        if job.get("location") and (loc_l in job["location"].lower() or job["location"].lower() in loc_l):
            loc_ok = True
    if loc_ok:
        score += 0.15
        reasons.append("in a location you want")

    # Employment type (0.10)
    if job["employment_type"] in (prefs.get("employment_types") or []):
        score += 0.10
        reasons.append(f"{job['employment_type'].replace('_', '-')} role")

    # Industry (0.05)
    industries = [i.lower() for i in (prefs.get("industries") or [])]
    if job.get("industry") and job["industry"].lower() in industries:
        score += 0.05

    # Salary overlap (0.05)
    min_sal = prefs.get("min_salary")
    if min_sal is not None and job.get("pay_max") is not None and float(job["pay_max"]) >= float(min_sal):
        score += 0.05

    # Behavioral similarity: overlap with titles they applied to/saved (0.05)
    if profile["history_tokens"] and (profile["history_tokens"] & title_tokens):
        score += 0.05
        reasons.append("similar to jobs you've engaged with")

    # Recency boost (0.05): full for <3 days old, linear decay to 14 days
    age_days = (datetime.now(timezone.utc) - job["created_at"]).days
    score += 0.05 * max(0.0, min(1.0, (14 - age_days) / 11))

    if job.get("is_featured"):
        score = min(score + 0.02, 1.0)

    return round(min(score, 1.0), 4), reasons


async def _candidate_signals(candidate_id) -> dict:
    skills = [r["name"] for r in await db.fetch(
        """select s.name from public.candidate_skills cs
           join public.skills s on s.id = cs.skill_id where cs.candidate_id = $1""",
        candidate_id,
    )]
    prefs_row = await db.fetchrow(
        "select * from public.candidate_preferences where candidate_id = $1", candidate_id
    )
    prefs = dict(prefs_row) if prefs_row else {}
    history = await db.fetch(
        """select j.title from public.applications a join public.jobs j on j.id = a.job_id
           where a.candidate_id = $1
           union
           select j.title from public.saved_jobs sj join public.jobs j on j.id = sj.job_id
           where sj.candidate_id = $1""",
        candidate_id,
    )
    history_tokens = set()
    for r in history:
        history_tokens |= _tokens(r["title"])
    return {"skills": skills, "prefs": prefs, "history_tokens": history_tokens}


async def refresh_recommendations(candidate_id) -> int:
    """Recomputes and rewrites the cache for one candidate. Preserves the
    dismissed flag so re-scoring doesn't resurface rejected jobs."""
    profile = await _candidate_signals(candidate_id)

    jobs = await db.fetch(
        """select j.*, c.industry
           from public.jobs j join public.companies c on c.id = j.company_id
           where j.status = 'open' and j.visibility_status = 'normal'
             and (j.visibility = 'public' or exists (
               select 1 from public.job_school_targets jst
               join public.candidate_school_affiliations csa on csa.school_id = jst.school_id
               where jst.job_id = j.id and csa.candidate_id = $1 and csa.verified
             ))
             and not exists (select 1 from public.applications a
                             where a.job_id = j.id and a.candidate_id = $1)""",
        candidate_id,
    )

    scored = []
    for row in jobs:
        s, _ = _score_job(dict(row), profile)
        if s > 0.05:
            scored.append((row["id"], s))
    scored.sort(key=lambda x: x[1], reverse=True)
    top = scored[:TOP_N]

    dismissed = {r["job_id"] for r in await db.fetch(
        "select job_id from public.job_recommendations where candidate_id = $1 and dismissed",
        candidate_id,
    )}
    await db.execute(
        "delete from public.job_recommendations where candidate_id = $1 and not dismissed",
        candidate_id,
    )
    for job_id, s in top:
        if job_id in dismissed:
            continue
        await db.execute(
            """insert into public.job_recommendations (candidate_id, job_id, score)
               values ($1, $2, $3)
               on conflict (candidate_id, job_id) do update
                 set score = excluded.score, generated_at = now()""",
            candidate_id, job_id, s,
        )
    return len(top)


async def get_recommendations(candidate_id, limit: int = 10, max_age_minutes: int = 30) -> list[dict]:
    """Serves from cache; recomputes first when the cache is empty or stale."""
    fresh = await db.fetchval(
        """select count(*) from public.job_recommendations
           where candidate_id = $1 and not dismissed
             and generated_at > now() - make_interval(mins => $2)""",
        candidate_id, max_age_minutes,
    )
    if not fresh:
        await refresh_recommendations(candidate_id)

    rows = await db.fetch(
        """select r.id as recommendation_id, r.score, r.generated_at,
                  j.id, j.title, j.location, j.work_mode, j.employment_type,
                  j.pay_min, j.pay_max, j.pay_currency, j.created_at, j.is_featured,
                  c.id as company_id, c.name as company_name, c.logo_url,
                  c.verification_status
           from public.job_recommendations r
           join public.jobs j on j.id = r.job_id
           join public.companies c on c.id = j.company_id
           where r.candidate_id = $1 and not r.dismissed
             and j.status = 'open' and j.visibility_status = 'normal'
           order by r.score desc
           limit $2""",
        candidate_id, limit,
    )
    await db.execute(
        """update public.job_recommendations set surfaced_at = now()
           where candidate_id = $1 and surfaced_at is null""",
        candidate_id,
    )
    return [dict(r) for r in rows]
