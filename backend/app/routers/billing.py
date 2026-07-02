from fastapi import APIRouter, Depends

from .. import db
from ..config import get_settings
from ..deps import get_current_user
from ..services.feature_gate import _period_start, _usage

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/status")
async def billing_status(user: dict = Depends(get_current_user)):
    """Everything the Upgrade/Subscription screen needs: current tier, trial
    countdown, and live usage against each free-tier limit."""
    s = get_settings()
    applications_used = await _usage(profile_id=user["id"], feature_key="applications_this_month")
    saved_searches = await db.fetchval(
        "select count(*) from public.saved_searches where profile_id = $1", user["id"])
    out = {
        "subscription_status": user["subscription_status"],
        "trial_ends_at": user["trial_ends_at"],
        "effective_tier": user["effective_tier"],
        "period_start": _period_start().isoformat(),
        "limits": {
            "applications_per_month": {"limit": s.free_applications_per_month, "used": applications_used},
            "saved_searches": {"limit": s.free_saved_searches, "used": saved_searches},
        },
        "premium_benefits": [
            "Unlimited applications per month",
            "Real-time AI job matching alerts (free tier gets weekly digests)",
            "See who viewed your profile",
            "Unlimited saved searches with alerts",
            "Priority placement in employer search results",
        ],
    }
    if user["role"] == "employer":
        companies = await db.fetch(
            """select c.id, c.name, c.subscription_status, c.trial_ends_at,
                      (select count(*) from public.jobs j
                       where j.company_id = c.id and j.status = 'open') as open_jobs
               from public.company_members cm join public.companies c on c.id = cm.company_id
               where cm.profile_id = $1""",
            user["id"],
        )
        out["companies"] = [
            {**dict(c), "open_jobs_limit": s.free_active_job_postings} for c in companies
        ]
        out["premium_benefits"] = [
            "Unlimited active job postings (free tier: "
            f"{s.free_active_job_postings} at once)",
            "Featured/boosted listing placement",
            "Advanced applicant analytics and funnel metrics",
            "Priority support",
        ]
    return out


@router.post("/upgrade")
async def upgrade_placeholder(user: dict = Depends(get_current_user)):
    """Deliberate stub. Real checkout (Stripe) plugs in here later: create a
    checkout session, and let the payment webhook flip subscription_status to
    'active'. Until then the platform-admin dev toggle simulates it."""
    return {
        "checkout_available": False,
        "message": "Payments aren't wired up yet. A platform admin can flip your account to "
                   "Premium from the admin dashboard (this is where Stripe checkout will go).",
    }
