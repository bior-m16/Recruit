"""Periodic personalized job digests + saved-search alerts.

Cadence is tier-aware: premium (incl. trialing) users get near-real-time
digests as matching jobs appear; free users get a weekly digest. Both loops
are started from the app lifespan and are safe to run every few minutes --
the per-user gap check makes the wake-up interval independent of cadence.
"""
import logging
from datetime import datetime, timedelta, timezone

from ... import db
from ...config import get_settings
from ...deps import effective_tier
from .. import notifications
from .engine import refresh_recommendations

logger = logging.getLogger("recruit.digests")


async def run_digest_cycle():
    s = get_settings()
    candidates = await db.fetch(
        """select p.* from public.profiles p
           join public.candidate_profiles cp on cp.id = p.id
           where p.account_status = 'active'"""
    )
    now = datetime.now(timezone.utc)
    for profile in candidates:
        profile = dict(profile)
        tier = effective_tier(profile)
        min_gap = (s.premium_digest_min_gap_seconds if tier == "premium"
                   else s.free_digest_min_gap_seconds)
        last = await db.fetchval(
            """select max(created_at) from public.notifications
               where profile_id = $1 and type = 'job_digest'""",
            profile["id"],
        )
        if last is not None and (now - last) < timedelta(seconds=min_gap):
            continue

        since = last or (now - timedelta(days=14))
        await refresh_recommendations(profile["id"])
        new_matches = await db.fetch(
            """select j.id, j.title, c.name as company_name, r.score
               from public.job_recommendations r
               join public.jobs j on j.id = r.job_id
               join public.companies c on c.id = j.company_id
               where r.candidate_id = $1 and not r.dismissed
                 and j.created_at > $2 and j.status = 'open'
               order by r.score desc limit 5""",
            profile["id"], since,
        )
        if not new_matches:
            continue
        payload = {
            "jobs": [{"id": str(r["id"]), "title": r["title"], "company": r["company_name"],
                      "score": float(r["score"])} for r in new_matches],
            "cadence": "realtime" if tier == "premium" else "weekly",
        }
        await notifications.notify(
            profile["id"], "job_digest", payload,
            email_subject=f"{len(new_matches)} new job matches on Recruit",
        )
    logger.info("digest cycle complete (%d candidates considered)", len(candidates))


async def run_saved_search_alerts():
    searches = await db.fetch(
        "select * from public.saved_searches where alerts_enabled"
    )
    for srch in searches:
        since = srch["last_alerted_at"] or srch["created_at"]
        filters = srch["filters"] or {}
        conditions = ["j.status = 'open'", "j.visibility_status = 'normal'",
                      "j.visibility = 'public'", "j.created_at > $1"]
        args = [since]

        def arg(v):
            args.append(v)
            return f"${len(args)}"

        if srch["query"]:
            conditions.append(
                f"(j.search_vector @@ plainto_tsquery('english', {arg(srch['query'])})"
                f" or j.title ilike {arg('%' + srch['query'] + '%')})"
            )
        if filters.get("employment_type"):
            conditions.append(f"j.employment_type = {arg(filters['employment_type'])}")
        if filters.get("work_mode"):
            conditions.append(f"j.work_mode = {arg(filters['work_mode'])}")
        if filters.get("location"):
            conditions.append(f"j.location ilike {arg('%' + filters['location'] + '%')}")

        rows = await db.fetch(
            f"""select j.id, j.title, c.name as company_name
                from public.jobs j join public.companies c on c.id = j.company_id
                where {' and '.join(conditions)} limit 5""",
            *args,
        )
        if not rows:
            continue
        await notifications.notify(
            srch["profile_id"], "saved_search_alert",
            {"saved_search_id": str(srch["id"]), "name": srch["name"],
             "jobs": [{"id": str(r["id"]), "title": r["title"], "company": r["company_name"]} for r in rows]},
            email_subject=f"New jobs for your saved search “{srch['name']}”",
        )
        await db.execute(
            "update public.saved_searches set last_alerted_at = now() where id = $1", srch["id"]
        )
