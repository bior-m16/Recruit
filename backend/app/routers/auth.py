from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from .. import db
from ..config import get_settings
from ..deps import get_current_user
from ..rate_limit import rate_limit
from ..security import (
    create_access_token, create_refresh_token, decode_token,
    generate_email_token, hash_password, verify_password,
)
from ..services import emails

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    role: str = Field(pattern="^(candidate|employer|school_admin)$")


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class VerifyIn(BaseModel):
    token: str


@router.post("/signup", dependencies=[Depends(rate_limit("signup", 10, 3600))])
async def signup(body: SignupIn):
    s = get_settings()
    existing = await db.fetchval("select 1 from auth.users where lower(email) = lower($1)", body.email)
    if existing:
        raise HTTPException(409, "An account with this email already exists")

    token = generate_email_token()
    # Inserting into auth.users fires handle_new_user(), which provisions the
    # public.profiles row with the role/full_name from the metadata.
    user_id = await db.fetchval(
        """insert into auth.users
             (email, encrypted_password, raw_user_meta_data, raw_app_meta_data,
              aud, role, confirmation_token)
           values (lower($1), $2, $3, '{"provider":"email","providers":["email"]}',
                   'authenticated', 'authenticated', $4)
           returning id""",
        body.email, hash_password(body.password),
        {"role": body.role, "full_name": body.full_name}, token,
    )
    # Start the 3-day full-access trial at signup (backend context may set
    # privileged columns; see migration 0015).
    await db.execute(
        """update public.profiles
           set subscription_status = 'trial', trial_ends_at = now() + make_interval(days => $2)
           where id = $1""",
        user_id, s.trial_days,
    )
    if body.role == "candidate":
        await db.execute(
            "insert into public.candidate_profiles (id) values ($1) on conflict do nothing", user_id
        )

    verify_url = f"{s.primary_frontend_origin}/verify-email?token={token}"
    await emails.send(
        body.email, "Verify your Recruit account",
        f"Welcome to Recruit! Confirm your email to activate your account: {verify_url}",
        category="verification")

    resp = {"id": str(user_id), "message": "Check your email to verify your account"}
    if s.dev_mode:
        resp["dev_verification_token"] = token  # surfaced in dev only
    return resp


@router.post("/verify-email")
async def verify_email(body: VerifyIn):
    row = await db.fetchrow(
        """update auth.users set email_confirmed_at = now(), confirmation_token = ''
           where confirmation_token = $1 and confirmation_token <> ''
             and email_confirmed_at is null
           returning id""",
        body.token,
    )
    if row is None:
        raise HTTPException(400, "Invalid or already-used verification token")
    return {"verified": True}


@router.post("/login", dependencies=[Depends(rate_limit("login", 20, 900))])
async def login(body: LoginIn):
    user = await db.fetchrow(
        "select id, encrypted_password, email_confirmed_at from auth.users where lower(email) = lower($1)",
        body.email,
    )
    if user is None or not verify_password(body.password, user["encrypted_password"] or ""):
        raise HTTPException(401, "Invalid email or password")
    if user["email_confirmed_at"] is None:
        raise HTTPException(403, "Email not verified yet — check your inbox")
    profile = await db.fetchrow("select account_status from public.profiles where id = $1", user["id"])
    if profile and profile["account_status"] == "suspended":
        raise HTTPException(403, "Account suspended")
    return {
        "access_token": create_access_token(str(user["id"])),
        "refresh_token": create_refresh_token(str(user["id"])),
        "token_type": "bearer",
    }


@router.post("/refresh")
async def refresh(body: RefreshIn):
    user_id = decode_token(body.refresh_token, "refresh")
    if user_id is None:
        raise HTTPException(401, "Invalid or expired refresh token")
    exists = await db.fetchval(
        "select 1 from public.profiles where id = $1 and account_status = 'active'", user_id
    )
    if not exists:
        raise HTTPException(401, "Account unavailable")
    return {"access_token": create_access_token(user_id), "token_type": "bearer"}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    out = {k: user[k] for k in (
        "id", "email", "role", "full_name", "headline", "bio", "avatar_url", "location",
        "subscription_status", "trial_ends_at", "effective_tier", "notification_prefs", "created_at",
    )}
    if user["role"] == "candidate":
        cand = await db.fetchrow("select * from public.candidate_profiles where id = $1", user["id"])
        out["candidate"] = dict(cand) if cand else None
    if user["role"] == "employer":
        out["companies"] = db.rows_to_dicts(await db.fetch(
            """select c.id, c.name, c.logo_url, c.verification_status, cm.role as member_role
               from public.company_members cm join public.companies c on c.id = cm.company_id
               where cm.profile_id = $1""", user["id"]))
    if user["role"] == "school_admin":
        out["schools"] = db.rows_to_dicts(await db.fetch(
            """select s.id, s.name, s.logo_url from public.school_admins sa
               join public.schools s on s.id = sa.school_id where sa.profile_id = $1""", user["id"]))
    trial_ends = user.get("trial_ends_at")
    now = datetime.now(timezone.utc)
    out["trial_active"] = (user["subscription_status"] == "trial"
                           and trial_ends is not None and trial_ends > now)
    if out["trial_active"]:
        out["trial_seconds_left"] = int((trial_ends - now).total_seconds())
    return out
