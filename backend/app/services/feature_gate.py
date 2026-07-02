"""Free-tier limit enforcement.

Everything monetization-related funnels through here so that wiring in real
billing later only means changing how `effective_tier` gets computed (a
Stripe webhook updating subscription_status) -- no endpoint changes.

Counters live in public.feature_usage (one row per owner/feature/month).
"""
from datetime import date

from .. import db
from ..config import get_settings
from ..deps import upgrade_required


def _period_start() -> date:
    today = date.today()
    return today.replace(day=1)


async def _usage(profile_id=None, company_id=None, feature_key: str = "") -> int:
    if profile_id is not None:
        val = await db.fetchval(
            """select count from public.feature_usage
               where profile_id = $1 and feature_key = $2 and period_start = $3""",
            profile_id, feature_key, _period_start(),
        )
    else:
        val = await db.fetchval(
            """select count from public.feature_usage
               where company_id = $1 and feature_key = $2 and period_start = $3""",
            company_id, feature_key, _period_start(),
        )
    return val or 0


async def increment_usage(feature_key: str, profile_id=None, company_id=None):
    if profile_id is not None:
        await db.execute(
            """insert into public.feature_usage (profile_id, feature_key, count, period_start)
               values ($1, $2, 1, $3)
               on conflict (profile_id, feature_key, period_start) where profile_id is not null
               do update set count = public.feature_usage.count + 1""",
            profile_id, feature_key, _period_start(),
        )
    else:
        await db.execute(
            """insert into public.feature_usage (company_id, feature_key, count, period_start)
               values ($1, $2, 1, $3)
               on conflict (company_id, feature_key, period_start) where company_id is not null
               do update set count = public.feature_usage.count + 1""",
            company_id, feature_key, _period_start(),
        )


async def ensure_can_apply(user: dict):
    if user["effective_tier"] == "premium":
        return
    limit = get_settings().free_applications_per_month
    used = await _usage(profile_id=user["id"], feature_key="applications_this_month")
    if used >= limit:
        raise upgrade_required(
            f"Free accounts can submit {limit} applications per month. "
            "Upgrade to Premium for unlimited applications."
        )


async def record_application(user: dict):
    await increment_usage("applications_this_month", profile_id=user["id"])


async def ensure_can_save_search(user: dict):
    if user["effective_tier"] == "premium":
        return
    limit = get_settings().free_saved_searches
    count = await db.fetchval(
        "select count(*) from public.saved_searches where profile_id = $1", user["id"]
    )
    if count >= limit:
        raise upgrade_required(
            f"Free accounts can keep {limit} saved searches. "
            "Upgrade to Premium for unlimited saved searches."
        )


async def ensure_can_open_job(user: dict, company_id):
    """Cap on simultaneously-open postings for free-tier companies."""
    company = await db.fetchrow(
        "select subscription_status, trial_ends_at from public.companies where id = $1", company_id
    )
    from ..deps import effective_tier
    tier = effective_tier({"subscription_status": company["subscription_status"],
                           "trial_ends_at": company["trial_ends_at"]})
    if tier == "premium" or user["effective_tier"] == "premium":
        return
    limit = get_settings().free_active_job_postings
    open_count = await db.fetchval(
        "select count(*) from public.jobs where company_id = $1 and status = 'open'", company_id
    )
    if open_count >= limit:
        raise upgrade_required(
            f"Free companies can have {limit} job postings open at once. "
            "Upgrade to Premium for unlimited active postings."
        )


async def ensure_can_feature_listing(user: dict, company_id):
    company = await db.fetchrow(
        "select subscription_status, trial_ends_at from public.companies where id = $1", company_id
    )
    from ..deps import effective_tier
    tier = effective_tier({"subscription_status": company["subscription_status"],
                           "trial_ends_at": company["trial_ends_at"]})
    if tier != "premium" and user["effective_tier"] != "premium":
        raise upgrade_required("Featured (boosted) listings are a Premium feature.")


def ensure_can_view_profile_viewers(user: dict):
    if user["effective_tier"] != "premium":
        raise upgrade_required('"Who viewed your profile" is a Premium feature.')
