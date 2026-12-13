from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from .. import db
from ..config import get_settings
from ..deps import get_current_user
from ..rate_limit import rate_limit
from ..security import (
    create_access_token, create_refresh_token, decode_token_payload,
    generate_email_token, hash_password, hash_reset_token, verify_password,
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


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)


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


@router.post("/forgot-password", dependencies=[Depends(rate_limit("forgot_password", 5, 900))])
async def forgot_password(body: ForgotPasswordIn):
    """Emails a single-use reset link. Always answers the same way, whether
    or not the email has an account, so it can't be used to probe for users."""
    s = get_settings()
    token = generate_email_token()
    user_id = await db.fetchval(
        """update auth.users set recovery_token = $2, recovery_sent_at = now()
           where lower(email) = lower($1)
           returning id""",
        body.email, hash_reset_token(token),
    )
    resp = {"message": "If an account exists for that email, we've sent a link to reset your password"}
    if user_id is None:
        return resp

    reset_url = f"{s.primary_frontend_origin}/reset-password?token={token}"
    await emails.send(
        body.email, "Reset your Recruit password",
        "Someone (hopefully you) asked to reset the password for your Recruit account.\n\n"
        f"Choose a new password here: {reset_url}\n\n"
        f"This link expires in {s.password_reset_minutes} minutes and can only be used once. "
        "If you didn't ask for this, you can ignore this email and your password won't change.",
        category="password_reset")
    if s.dev_mode:
        resp["dev_reset_token"] = token  # surfaced in dev only
    return resp


@router.post("/reset-password", dependencies=[Depends(rate_limit("reset_password", 20, 900))])
async def reset_password(body: ResetPasswordIn):
    s = get_settings()
    changed_at = int(datetime.now(timezone.utc).timestamp())
    # Consumes the token atomically: only one request can win it. Following
    # the link also proves the user owns the inbox, so an unverified account
    # becomes verified. password_changed_at lets /refresh reject sessions
    # issued before the reset (e.g. an attacker's).
    row = await db.fetchrow(
        """update auth.users
           set encrypted_password = $2,
               recovery_token = '',
               recovery_sent_at = null,
               email_confirmed_at = coalesce(email_confirmed_at, now()),
               confirmation_token = '',
               raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb)
                                   || jsonb_build_object('password_changed_at', $3::bigint),
               updated_at = now()
           where recovery_token = $1 and recovery_token <> ''
             and recovery_sent_at > now() - make_interval(mins => $4)
           returning id, email""",
        hash_reset_token(body.token), hash_password(body.password), changed_at,
        s.password_reset_minutes,
    )
    if row is None:
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    await emails.send(
        row["email"], "Your Recruit password was changed",
        "The password for your Recruit account was just changed and you've been signed out "
        "everywhere else. If this wasn't you, reset your password again right away and "
        "contact support.",
        category="security")
    return {"reset": True}


@router.post("/refresh")
async def refresh(body: RefreshIn):
    claims = decode_token_payload(body.refresh_token, "refresh")
    if claims is None or not claims.get("sub"):
        raise HTTPException(401, "Invalid or expired refresh token")
    user_id = claims["sub"]
    changed_at = await db.fetchval(
        "select (raw_app_meta_data->>'password_changed_at')::bigint from auth.users where id = $1",
        user_id,
    )
    # iat has 1-second resolution, so a token minted in the same second as the
    # reset is treated as pre-reset (fails safe: worst case, sign in again).
    if changed_at is not None and int(claims.get("iat", 0)) <= changed_at:
        raise HTTPException(401, "Session ended because the password was changed")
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
