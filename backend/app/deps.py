from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request

from . import db
from .security import decode_token


async def get_current_user(request: Request) -> dict:
    """Authenticates the Bearer access token and returns the profile row
    (plus computed `effective_tier`). 401 on any failure."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    user_id = decode_token(auth[7:], "access")
    if user_id is None:
        raise HTTPException(401, "Invalid or expired token")
    profile = await db.fetchrow("select * from public.profiles where id = $1", user_id)
    if profile is None:
        raise HTTPException(401, "Unknown user")
    if profile["account_status"] == "suspended":
        raise HTTPException(403, "Account suspended")
    user = dict(profile)
    user["effective_tier"] = effective_tier(user)
    return user


def effective_tier(profile: dict) -> str:
    """Maps stored subscription state to what the user can actually do.

    'premium'  -> paid, or still inside the 3-day full-access trial
    'free'     -> free tier (including expired trials)
    """
    status = profile["subscription_status"]
    if status == "active":
        return "premium"
    if status == "trial":
        ends = profile.get("trial_ends_at")
        if ends is not None and ends > datetime.now(timezone.utc):
            return "premium"
    return "free"


def require_roles(*roles: str):
    async def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, f"Requires one of roles: {', '.join(roles)}")
        return user

    return checker


require_admin = require_roles("platform_admin")
require_employer = require_roles("employer", "platform_admin")
require_candidate = require_roles("candidate", "platform_admin")
require_school_admin = require_roles("school_admin", "platform_admin")


async def require_company_role(user: dict, company_id, roles=("owner", "recruiter", "member")) -> str:
    """Asserts the user belongs to the company with one of the given roles
    (platform admins always pass). Returns the member role."""
    if user["role"] == "platform_admin":
        return "owner"
    row = await db.fetchrow(
        "select role from public.company_members where company_id = $1 and profile_id = $2",
        company_id, user["id"],
    )
    if row is None or row["role"] not in roles:
        raise HTTPException(403, "Not authorized for this company")
    return row["role"]


def upgrade_required(detail: str) -> HTTPException:
    # 402 so the frontend can uniformly surface the upgrade sheet.
    return HTTPException(402, {"code": "upgrade_required", "message": detail})
