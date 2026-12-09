import logging
from typing import Optional
from uuid import UUID

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import db
from ..config import get_settings
from ..deps import get_current_user, require_company_role
from ..services import payments
from ..services.feature_gate import _period_start, _usage

logger = logging.getLogger("recruit.billing")

router = APIRouter(prefix="/api/billing", tags=["billing"])

# Stripe subscription status -> our subscription_status. None = leave the
# stored status alone (e.g. 'incomplete': first payment hasn't gone through
# yet, so don't grant Premium, but don't wipe an in-app trial either).
STRIPE_STATUS_MAP = {
    "active": "active",
    "trialing": "active",
    "past_due": "past_due",
    "unpaid": "past_due",
    "canceled": "canceled",
    "incomplete_expired": "canceled",
    "paused": "canceled",
    "incomplete": None,
}

@router.get("/status")
async def billing_status(user: dict = Depends(get_current_user)):
    """Everything the Upgrade/Subscription screen needs: current tier, trial
    countdown, and live usage against each free-tier limit."""
    s = get_settings()
    applications_used = await _usage(profile_id=user["id"], feature_key="applications_this_month")
    saved_searches = await db.fetchval(
        "select count(*) from public.saved_searches where profile_id = $1", user["id"])
    out = {
        "checkout_available": payments.checkout_enabled(),
        "has_billing_account": bool(user.get("stripe_customer_id")),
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
                      cm.role as member_role,
                      (c.stripe_customer_id is not null) as has_billing_account,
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


# ---------------------------------------------------------------------------
# Checkout + customer portal
# ---------------------------------------------------------------------------

class CheckoutIn(BaseModel):
    # Set to buy Premium for a company (employer plan); omit for the
    # signed-in user's own Premium (job-seeker plan).
    company_id: Optional[UUID] = None


async def _billing_owner(user: dict, company_id: Optional[UUID]) -> tuple[str, str, Optional[str], Optional[str], str]:
    """Resolves who is being billed: (owner_type, owner_id, stripe_customer_id,
    stripe_subscription_id, subscription_status). Only company owners (or
    platform admins) can manage a company's plan."""
    if company_id is not None:
        await require_company_role(user, company_id, roles=("owner",))
        row = await db.fetchrow(
            """select id, stripe_customer_id, stripe_subscription_id, subscription_status
               from public.companies where id = $1""", company_id)
        if row is None:
            raise HTTPException(404, "Company not found")
        return ("company", str(row["id"]), row["stripe_customer_id"],
                row["stripe_subscription_id"], row["subscription_status"])
    if user["role"] == "employer":
        raise HTTPException(400, "Employers upgrade a company: pass company_id")
    return ("profile", str(user["id"]), user.get("stripe_customer_id"),
            user.get("stripe_subscription_id"), user["subscription_status"])


@router.post("/checkout")
async def create_checkout(body: CheckoutIn, user: dict = Depends(get_current_user)):
    """Starts a Stripe Checkout session for Premium and returns its URL; the
    frontend redirects there. The plan itself is switched by the webhook (or
    by /checkout/confirm when the user lands back on the success page)."""
    if not payments.checkout_enabled():
        raise HTTPException(503, {
            "code": "checkout_unavailable",
            "message": "Payments aren't set up yet. A platform admin can switch your plan "
                       "to Premium from the admin dashboard in the meantime.",
        })
    s = get_settings()
    owner_type, owner_id, customer_id, subscription_id, status = await _billing_owner(user, body.company_id)
    if subscription_id and status in ("active", "past_due"):
        raise HTTPException(409, {
            "code": "already_subscribed",
            "message": "This account already has a Premium subscription. Use Manage billing to change it.",
        })

    origin = s.primary_frontend_origin
    metadata = {"owner_type": owner_type, "owner_id": owner_id, "purchased_by": str(user["id"])}
    params = {
        "mode": "subscription",
        "line_items": [{
            "price": s.stripe_price_employer if owner_type == "company" else s.stripe_price_candidate,
            "quantity": 1,
        }],
        "client_reference_id": f"{owner_type}:{owner_id}",
        "metadata": metadata,
        "subscription_data": {"metadata": metadata},
        "allow_promotion_codes": True,
        "success_url": f"{origin}/upgrade?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{origin}/upgrade?checkout=canceled",
    }
    if customer_id:
        params["customer"] = customer_id
    else:
        params["customer_email"] = user["email"]
    try:
        session = await payments.create_checkout_session(params)
    except stripe.StripeError:
        logger.exception("stripe checkout session failed")
        raise HTTPException(502, "Couldn't start checkout. Please try again in a moment.")
    return {"url": session["url"]}


class ConfirmIn(BaseModel):
    session_id: str


@router.post("/checkout/confirm")
async def confirm_checkout(body: ConfirmIn, user: dict = Depends(get_current_user)):
    """Called by the success page so the plan switches immediately, without
    waiting for the webhook. Safe to repeat; the webhook does the same work."""
    if not payments.checkout_enabled():
        raise HTTPException(503, "Payments aren't set up")
    try:
        session = await payments.retrieve_checkout_session(body.session_id)
    except stripe.StripeError:
        raise HTTPException(404, "Checkout session not found")
    owner_type, owner_id = _owner_from(session.get("metadata"), session.get("client_reference_id"))
    if owner_type is None:
        raise HTTPException(404, "Checkout session not found")
    # Only the person who paid (or a company owner) can confirm it.
    if owner_type == "profile" and owner_id != str(user["id"]):
        raise HTTPException(403, "Not your checkout session")
    if owner_type == "company":
        await require_company_role(user, owner_id, roles=("owner",))
    status = await _apply_checkout_session(session)
    return {"subscription_status": status}


@router.post("/portal")
async def billing_portal(body: CheckoutIn, user: dict = Depends(get_current_user)):
    """Stripe customer portal: update card, view invoices, cancel."""
    if not get_settings().stripe_secret_key:
        raise HTTPException(503, "Payments aren't set up")
    _, _, customer_id, _, _ = await _billing_owner(user, body.company_id)
    if not customer_id:
        raise HTTPException(404, "No billing account yet. Upgrade first.")
    try:
        session = await payments.create_portal_session(
            customer_id, f"{get_settings().primary_frontend_origin}/upgrade")
    except stripe.StripeError:
        logger.exception("stripe portal session failed")
        raise HTTPException(502, "Couldn't open billing. Please try again in a moment.")
    return {"url": session["url"]}


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------

def _owner_from(metadata: Optional[dict], client_reference_id: Optional[str] = None):
    metadata = metadata or {}
    owner_type, owner_id = metadata.get("owner_type"), metadata.get("owner_id")
    if not (owner_type and owner_id) and client_reference_id and ":" in client_reference_id:
        owner_type, owner_id = client_reference_id.split(":", 1)
    if owner_type not in ("profile", "company") or not owner_id:
        return None, None
    try:
        UUID(owner_id)
    except ValueError:
        return None, None
    return owner_type, owner_id


def _id(value) -> Optional[str]:
    """Stripe fields like `customer` are an id string or an expanded object."""
    if isinstance(value, dict):
        return value.get("id")
    return value


async def _apply_subscription(sub: dict, owner_type: Optional[str] = None,
                              owner_id: Optional[str] = None) -> Optional[str]:
    """Writes a Stripe subscription's state onto its owner. Returns the new
    subscription_status, or None if nothing was changed."""
    if owner_type is None:
        owner_type, owner_id = _owner_from(sub.get("metadata"))
    table = {"profile": "public.profiles", "company": "public.companies"}
    sub_id, customer_id = sub["id"], _id(sub.get("customer"))

    if owner_type is None:
        # Subscription created outside our checkout (e.g. in the dashboard):
        # fall back to whoever already holds this subscription or customer.
        for t, kind in ((table["profile"], "profile"), (table["company"], "company")):
            row = await db.fetchrow(
                f"select id from {t} where stripe_subscription_id = $1 or stripe_customer_id = $2",
                sub_id, customer_id)
            if row:
                owner_type, owner_id = kind, str(row["id"])
                break
    if owner_type is None:
        logger.warning("stripe subscription %s has no matching owner; ignoring", sub_id)
        return None

    t = table[owner_type]
    current = await db.fetchrow(f"select stripe_subscription_id from {t} where id = $1", owner_id)
    if current is None:
        logger.warning("stripe subscription %s points at missing %s %s", sub_id, owner_type, owner_id)
        return None
    new_status = STRIPE_STATUS_MAP.get(sub.get("status"))
    # An event about an older subscription must not override a newer one.
    if current["stripe_subscription_id"] and current["stripe_subscription_id"] != sub_id:
        if new_status != "active":
            return None
    if new_status is None:
        await db.execute(
            f"update {t} set stripe_customer_id = coalesce(stripe_customer_id, $2) where id = $1",
            owner_id, customer_id)
        return None
    await db.execute(
        f"""update {t} set subscription_status = $2, stripe_subscription_id = $3,
                stripe_customer_id = coalesce($4, stripe_customer_id),
                trial_ends_at = case when $2 = 'active' then null else trial_ends_at end
            where id = $1""",
        owner_id, new_status, sub_id, customer_id)
    logger.info("billing: %s %s -> %s (%s)", owner_type, owner_id, new_status, sub_id)
    return new_status


async def _apply_checkout_session(session: dict) -> Optional[str]:
    owner_type, owner_id = _owner_from(session.get("metadata"), session.get("client_reference_id"))
    sub_id = _id(session.get("subscription"))
    if owner_type is None or not sub_id or session.get("mode") != "subscription":
        return None
    # Re-read the subscription so we act on its current state, not on what
    # it was when this (possibly delayed or replayed) event was created.
    sub = await payments.retrieve_subscription(sub_id)
    sub.setdefault("customer", session.get("customer"))
    return await _apply_subscription(sub, owner_type, owner_id)


@router.post("/webhook", include_in_schema=False)
async def stripe_webhook(request: Request):
    payload = await request.body()
    try:
        event = payments.construct_event(payload, request.headers.get("stripe-signature"))
    except payments.PaymentsNotConfigured:
        raise HTTPException(503, "Webhook secret not configured")
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid signature")

    inserted = await db.fetchval(
        """insert into public.stripe_events (id, type) values ($1, $2)
           on conflict (id) do nothing returning id""", event["id"], event["type"])
    if inserted is None:
        return {"received": True, "duplicate": True}

    obj = event["data"]["object"]
    try:
        if event["type"] == "checkout.session.completed":
            await _apply_checkout_session(obj)
        elif event["type"] in ("customer.subscription.created",
                               "customer.subscription.updated",
                               "customer.subscription.deleted"):
            # Fetch the latest state: Stripe doesn't guarantee event order.
            try:
                sub = await payments.retrieve_subscription(obj["id"])
            except stripe.InvalidRequestError:
                sub = obj
            await _apply_subscription(sub)
    except Exception:
        # Let Stripe retry: forget we saw it.
        await db.execute("delete from public.stripe_events where id = $1", event["id"])
        raise
    return {"received": True}
