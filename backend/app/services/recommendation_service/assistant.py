"""Conversational assistant surface ("Recruit AI").

Two backends sit behind the single `answer()` entry point:

* **Claude** (`llm.py`) -- used when an Anthropic API key is configured. Claude
  runs a tool-calling loop over the data helpers below, so it can combine
  intents ("remote internships like the ones I applied to") and hold a short
  conversation.
* **Rules** (`answer_rules()`) -- the original keyword intent router. Used
  when no key is set, and as the automatic fallback if the Claude call fails.

Both return {reply, jobs?, suggestions?}; the frontend renders job cards
inline in the chat. The data helpers are the only code that touches the
database, and every one of them is scoped to the signed-in user by the
server -- the model never chooses whose data it reads.
"""
import logging
import re

from ... import db
from ...config import get_settings
from .engine import get_recommendations

log = logging.getLogger(__name__)

_EMPLOYMENT_TYPES = {
    "internship": "internship", "intern": "internship",
    "full-time": "full_time", "full time": "full_time", "fulltime": "full_time",
    "part-time": "part_time", "part time": "part_time",
    "contract": "contract", "co-op": "internship", "coop": "internship",
}


def _parse_filters(text: str) -> dict:
    t = text.lower()
    filters = {}
    for phrase, et in _EMPLOYMENT_TYPES.items():
        if phrase in t:
            filters["employment_type"] = et
            break
    if "remote" in t:
        filters["work_mode"] = "remote"
    elif "hybrid" in t:
        filters["work_mode"] = "hybrid"
    m = re.search(r"\bin ([a-z .]+?)(?:$|[,.?!])", t)
    if m and m.group(1).strip() not in ("tech", "general"):
        filters["location"] = m.group(1).strip()
    m = re.search(r"(?:over|above|at least) \$?([\d,]+)k?", t)
    if m:
        amount = float(m.group(1).replace(",", ""))
        if "k" in m.group(0):
            amount *= 1000
        filters["min_pay"] = amount
    return filters


# --- Data helpers (shared by the rules router and Claude's tools) -------------

async def search_jobs(query: str, filters: dict, limit: int = 5) -> list[dict]:
    conditions = ["j.status = 'open'", "j.visibility_status = 'normal'", "j.visibility = 'public'"]
    args = []

    def arg(v):
        args.append(v)
        return f"${len(args)}"

    if query.strip():
        conditions.append(
            f"(j.search_vector @@ plainto_tsquery('english', {arg(query)})"
            f" or j.title ilike {arg('%' + query + '%')})"
        )
    if filters.get("employment_type"):
        conditions.append(f"j.employment_type = {arg(filters['employment_type'])}")
    if filters.get("work_mode"):
        conditions.append(f"j.work_mode = {arg(filters['work_mode'])}")
    if filters.get("location"):
        conditions.append(f"j.location ilike {arg('%' + filters['location'] + '%')}")
    if filters.get("min_pay"):
        conditions.append(f"j.pay_max >= {arg(float(filters['min_pay']))}")

    rows = await db.fetch(
        f"""select j.id, j.title, j.location, j.work_mode, j.employment_type,
                   j.pay_min, j.pay_max, j.pay_currency, j.created_at, j.is_featured,
                   c.id as company_id, c.name as company_name, c.logo_url, c.verification_status
            from public.jobs j join public.companies c on c.id = j.company_id
            where {' and '.join(conditions)}
            order by j.is_featured desc, j.created_at desc
            limit {int(limit)}""",
        *args,
    )
    return [dict(r) for r in rows]


# Kept for backwards compatibility with any caller of the old private name.
_search_jobs = search_jobs


async def my_applications(user: dict, limit: int = 8) -> list[dict]:
    rows = await db.fetch(
        """select a.status, a.applied_at, j.title, c.name as company_name, j.id as job_id
           from public.applications a
           join public.jobs j on j.id = a.job_id
           join public.companies c on c.id = j.company_id
           where a.candidate_id = $1 order by a.applied_at desc limit $2""",
        user["id"], limit,
    )
    return [dict(r) for r in rows]


async def profile_gaps(user: dict) -> list[str]:
    """Concrete, ordered suggestions for strengthening the user's profile."""
    checks = []
    cand = await db.fetchrow("select * from public.candidate_profiles where id = $1", user["id"])
    if cand:
        if not cand["resume_url"]:
            checks.append("Upload a resume — one-click apply needs it.")
        if not cand["open_to_work"]:
            checks.append("Turn on 'Open to work' so employers can find you.")
        n_skills = await db.fetchval("select count(*) from public.candidate_skills where candidate_id = $1", user["id"])
        if (n_skills or 0) < 3:
            checks.append("Add at least 3 skills — they drive your job matching score.")
        n_exp = await db.fetchval("select count(*) from public.work_experiences where candidate_id = $1", user["id"])
        if not n_exp:
            checks.append("Add work experience (internships and projects count).")
        prefs = await db.fetchrow("select * from public.candidate_preferences where candidate_id = $1", user["id"])
        if prefs is None:
            checks.append("Set job preferences (desired roles, locations, salary) to sharpen recommendations.")
    if not user.get("headline"):
        checks.append("Write a headline — it's the first thing recruiters see.")
    return checks


async def upcoming_events(limit: int = 5) -> list[dict]:
    rows = await db.fetch(
        """select title, start_time, event_type from public.events
           where start_time > now() order by start_time limit $1""", limit)
    return [dict(r) for r in rows]


def subscription_summary(user: dict) -> str:
    settings = get_settings()
    tier = user["effective_tier"]
    base = ("You're currently on full Premium access. " if tier == "premium"
            else "You're on the free tier. ")
    return base + (f"Every account starts with a {settings.trial_days}-day full-access trial. Premium unlocks "
                   "unlimited applications, real-time AI job alerts, who-viewed-your-profile, "
                   "and boosted listings for employers. See Settings → Subscription for details.")


# --- Entry point ---------------------------------------------------------------

async def answer(user: dict, message: str, history: list[dict] | None = None) -> dict:
    """Answer one chat turn. Uses Claude when configured, otherwise the rules."""
    from . import llm  # local import: keeps the anthropic SDK optional at import time

    if llm.enabled():
        try:
            result = await llm.answer(user, message, history or [])
            if result is not None:
                return result
        except Exception:  # never let an LLM outage break the chat
            log.exception("Claude assistant failed; falling back to rules")
    return await answer_rules(user, message)


async def answer_rules(user: dict, message: str) -> dict:
    t = message.lower().strip()

    if re.fullmatch(r"(hi|hello|hey|yo|good (morning|afternoon|evening))[!. ]*", t):
        return {
            "reply": f"Hi {user['full_name'].split(' ')[0] or 'there'}! I'm Recruit AI. "
                     "I can recommend jobs matched to your profile, search openings, check your "
                     "application statuses, or suggest profile improvements. What would you like to do?",
            "suggestions": ["Recommend jobs for me", "Show my applications", "How can I improve my profile?"],
        }

    if any(k in t for k in ("recommend", "for me", "match", "suggest a job", "best jobs")):
        if user["role"] != "candidate":
            return {"reply": "Job recommendations are built for candidate accounts. As an employer you can post jobs and browse applicants instead."}
        jobs = await get_recommendations(user["id"], limit=5)
        if not jobs:
            return {"reply": "I don't have strong matches yet. Add skills and preferences to your profile (roles, locations, salary) and I'll have much better suggestions.",
                    "suggestions": ["How can I improve my profile?"]}
        return {"reply": "Here are your top matches right now, ranked by fit with your skills, preferences and activity:", "jobs": jobs}

    if any(k in t for k in ("my application", "application status", "applied", "my apps")):
        rows = await my_applications(user)
        if not rows:
            return {"reply": "You haven't applied to anything yet. Want me to recommend some jobs?",
                    "suggestions": ["Recommend jobs for me"]}
        lines = [f"• {r['title']} at {r['company_name']} — {r['status'].replace('_', ' ')}" for r in rows]
        return {"reply": "Here's where your applications stand:\n" + "\n".join(lines)}

    if any(k in t for k in ("improve my profile", "profile tip", "profile advice", "complete my profile")):
        checks = await profile_gaps(user)
        if not checks:
            return {"reply": "Your profile looks complete — nice work. Keep your skills current and I'll keep the matches flowing."}
        return {"reply": "Here's what would strengthen your profile most:\n" + "\n".join(f"• {c}" for c in checks)}

    if any(k in t for k in ("premium", "trial", "upgrade", "subscription")):
        return {"reply": subscription_summary(user)}

    if any(k in t for k in ("event", "career fair", "fair")):
        rows = await upcoming_events()
        if not rows:
            return {"reply": "No upcoming events right now — check the Events page later."}
        lines = [f"• {r['title']} ({r['event_type'].replace('_', ' ')}) — {r['start_time']:%b %d, %Y}" for r in rows]
        return {"reply": "Upcoming events:\n" + "\n".join(lines)}

    # Default: treat the message as a job search with parsed filters.
    filters = _parse_filters(t)
    query = re.sub(
        r"\b(find|show|me|jobs?|search|for|please|looking|hiring|remote|hybrid|onsite|internship|full.?time|part.?time|contract)\b",
        " ", t)
    query = re.sub(r"\s+", " ", query).strip(" ?.!,")
    jobs = await search_jobs(query, filters)
    if jobs:
        return {"reply": f"Here's what I found{' for ' + repr(query) if query else ''}:", "jobs": jobs}
    return {
        "reply": "I couldn't find open roles matching that. Try different keywords, or ask me to "
                 "'recommend jobs for me' to use your profile-based matches instead.",
        "suggestions": ["Recommend jobs for me", "Show my applications"],
    }
