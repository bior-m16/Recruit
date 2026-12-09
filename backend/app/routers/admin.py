from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import require_admin
from ..services import notifications

router = APIRouter(prefix="/api/admin", tags=["admin"])

MOD_TABLES = {"post": "public.posts", "job": "public.jobs"}


class ModerationDecisionIn(BaseModel):
    action: str = Field(pattern="^(approve|reject|escalate)$")
    notes: str | None = Field(None, max_length=2000)


class SubscriptionIn(BaseModel):
    subscription_status: str = Field(pattern="^(free|trial|active|past_due|canceled)$")


class SettingIn(BaseModel):
    value: dict | list | int | str | bool


@router.get("/metrics")
async def metrics(admin: dict = Depends(require_admin)):
    row = await db.fetchrow(
        """select
             (select count(*) from public.profiles) as total_users,
             (select count(*) from public.profiles where role = 'candidate') as candidates,
             (select count(*) from public.profiles where role = 'employer') as employers,
             (select count(*) from public.companies) as companies,
             (select count(*) from public.companies where verification_status = 'pending') as pending_verifications,
             (select count(*) from public.jobs where status = 'open') as open_jobs,
             (select count(*) from public.applications) as applications,
             (select count(*) from public.posts) as posts,
             (select count(*) from public.reports where status in ('open','under_review')) as open_reports,
             (select count(*) from public.profiles where created_at > now() - interval '7 days') as new_users_7d,
             (select count(*) from public.applications where applied_at > now() - interval '7 days') as applications_7d,
             (select count(*) from public.profiles where subscription_status = 'active') as premium_users"""
    )
    return dict(row)


# --- user management ---------------------------------------------------------

@router.get("/users")
async def list_users(q: str = "", role: str = "", limit: int = 30, offset: int = 0,
                     admin: dict = Depends(require_admin)):
    conditions, args = ["true"], []

    def arg(v):
        args.append(v)
        return f"${len(args)}"

    if q:
        conditions.append(f"(p.full_name ilike {arg('%' + q + '%')} or p.email ilike {arg('%' + q + '%')})")
    if role:
        conditions.append(f"p.role = {arg(role)}")
    rows = await db.fetch(
        f"""select p.id, p.email, p.full_name, p.role, p.account_status,
                   p.subscription_status, p.trial_ends_at, p.created_at
            from public.profiles p where {' and '.join(conditions)}
            order by p.created_at desc limit {min(limit, 100)} offset {max(offset, 0)}""",
        *args,
    )
    return db.rows_to_dicts(rows)


@router.post("/users/{profile_id}/suspend")
async def suspend_user(profile_id: str, suspend: bool = True, admin: dict = Depends(require_admin)):
    if str(profile_id) == str(admin["id"]):
        raise HTTPException(400, "You can't suspend yourself")
    status = "suspended" if suspend else "active"
    res = await db.execute(
        "update public.profiles set account_status = $2 where id = $1", profile_id, status)
    if res == "UPDATE 0":
        raise HTTPException(404, "User not found")
    await db.execute(
        """insert into public.moderation_actions (target_type, target_id, action, admin_id, notes)
           values ('profile', $1, $2, $3, null)""",
        profile_id, "account_suspended" if suspend else "account_reinstated", admin["id"],
    )
    return {"account_status": status}


@router.post("/users/{profile_id}/subscription")
async def set_subscription(profile_id: str, body: SubscriptionIn, admin: dict = Depends(require_admin)):
    """Dev/admin toggle standing in for the future billing webhook."""
    res = await db.execute(
        "update public.profiles set subscription_status = $2 where id = $1",
        profile_id, body.subscription_status)
    if res == "UPDATE 0":
        raise HTTPException(404, "User not found")
    return {"subscription_status": body.subscription_status}


# --- employer verification queue ----------------------------------------------

@router.get("/companies/pending")
async def pending_companies(admin: dict = Depends(require_admin)):
    rows = await db.fetch(
        """select c.id, c.name, c.website, c.industry, c.size, c.verification_status,
                  c.verification_note, c.verification_documents, c.verification_submitted_at,
                  c.created_at,
                  p.full_name as owner_name, p.email as owner_email
           from public.companies c
           left join public.profiles p on p.id = c.created_by
           where c.verification_status in ('pending', 'unverified')
           order by (c.verification_status = 'pending') desc,
                    c.verification_submitted_at asc nulls last""")
    out = db.rows_to_dicts(rows)
    for c in out:
        # Cheap signal for the reviewing admin: does the owner's email domain
        # match the company website domain?
        website = (c.get("website") or "").replace("https://", "").replace("http://", "").split("/")[0]
        email_domain = (c.get("owner_email") or "").split("@")[-1]
        c["email_domain_matches"] = bool(website) and (
            email_domain in website or website.replace("www.", "") in email_domain)
    return out


@router.post("/companies/{company_id}/verify")
async def verify_company(company_id: str, approve: bool, admin: dict = Depends(require_admin)):
    company = await db.fetchrow(
        "select id, name, created_by from public.companies where id = $1", company_id)
    if company is None:
        raise HTTPException(404, "Company not found")
    if approve:
        await db.execute(
            """update public.companies set verification_status = 'verified', verified_at = now()
               where id = $1""", company_id)
    else:
        await db.execute(
            "update public.companies set verification_status = 'unverified' where id = $1", company_id)
    members = await db.fetch(
        "select profile_id from public.company_members where company_id = $1 and role = 'owner'",
        company_id)
    for m in members:
        await notifications.notify(
            m["profile_id"], "company_verification",
            {"company_id": str(company_id), "company_name": company["name"],
             "approved": approve},
            email_subject=f"Your company {company['name']} verification "
                          f"{'was approved' if approve else 'needs more info'}",
        )
    return {"verification_status": "verified" if approve else "unverified"}


# --- moderation queue -----------------------------------------------------------

@router.get("/moderation")
async def moderation_queue(admin: dict = Depends(require_admin)):
    reports = db.rows_to_dicts(await db.fetch(
        """select r.target_type, r.target_id,
                  count(*) as report_count,
                  array_agg(distinct r.reason) as reasons,
                  min(r.created_at) as first_reported_at,
                  max(r.created_at) as last_reported_at
           from public.reports r
           where r.status in ('open', 'under_review')
           group by r.target_type, r.target_id
           order by report_count desc, last_reported_at desc"""))
    for item in reports:
        if item["target_type"] == "post":
            content = await db.fetchrow(
                """select p.content, p.visibility_status, pr.full_name as author_name, pr.id as author_id
                   from public.posts p join public.profiles pr on pr.id = p.author_profile_id
                   where p.id = $1""", item["target_id"])
        elif item["target_type"] == "job":
            content = await db.fetchrow(
                """select j.title as content, j.visibility_status, c.name as author_name,
                          j.created_by as author_id
                   from public.jobs j join public.companies c on c.id = j.company_id
                   where j.id = $1""", item["target_id"])
        elif item["target_type"] == "comment":
            content = await db.fetchrow(
                """select pc.content, 'normal' as visibility_status, pr.full_name as author_name,
                          pr.id as author_id
                   from public.post_comments pc join public.profiles pr on pr.id = pc.author_profile_id
                   where pc.id = $1""", item["target_id"])
        elif item["target_type"] == "message":
            content = await db.fetchrow(
                """select m.content, 'normal' as visibility_status, pr.full_name as author_name,
                          m.sender_id as author_id
                   from public.messages m join public.profiles pr on pr.id = m.sender_id
                   where m.id = $1""", item["target_id"])
        else:
            content = await db.fetchrow(
                """select coalesce(headline, full_name) as content, 'normal' as visibility_status,
                          full_name as author_name, id as author_id
                   from public.profiles where id = $1""", item["target_id"])
        item["target"] = dict(content) if content else None
    # Auto-limited items (spam heuristics) that may have no report rows yet.
    limited = db.rows_to_dicts(await db.fetch(
        """select 'post' as target_type, p.id as target_id, p.content, p.created_at,
                  pr.full_name as author_name
           from public.posts p join public.profiles pr on pr.id = p.author_profile_id
           where p.visibility_status = 'limited_reach'
           union all
           select 'job', j.id, j.title, j.created_at, c.name
           from public.jobs j join public.companies c on c.id = j.company_id
           where j.visibility_status = 'limited_reach'
           order by created_at desc"""))
    return {"reported": reports, "limited_reach": limited}


@router.post("/moderation/{target_type}/{target_id}")
async def moderate(target_type: str, target_id: str, body: ModerationDecisionIn,
                   admin: dict = Depends(require_admin)):
    if target_type not in ("post", "job", "comment", "message", "profile"):
        raise HTTPException(400, "Bad target_type")

    author_id = None
    if target_type == "post":
        author_id = await db.fetchval(
            "select author_profile_id from public.posts where id = $1", target_id)
    elif target_type == "job":
        author_id = await db.fetchval("select created_by from public.jobs where id = $1", target_id)
    elif target_type == "comment":
        author_id = await db.fetchval(
            "select author_profile_id from public.post_comments where id = $1", target_id)
    elif target_type == "message":
        author_id = await db.fetchval("select sender_id from public.messages where id = $1", target_id)
    elif target_type == "profile":
        author_id = target_id
    if author_id is None:
        raise HTTPException(404, "Target not found")

    if body.action == "approve":
        if target_type in MOD_TABLES:
            await db.execute(
                f"update {MOD_TABLES[target_type]} set visibility_status = 'normal' where id = $1",
                target_id)
        action = "restored"
        note_to_poster = "was reviewed and restored"
    elif body.action == "reject":
        if target_type in MOD_TABLES:
            await db.execute(
                f"update {MOD_TABLES[target_type]} set visibility_status = 'removed' where id = $1",
                target_id)
        elif target_type == "comment":
            await db.execute("delete from public.post_comments where id = $1", target_id)
        action = "removed"
        note_to_poster = "was removed for violating our guidelines"
    else:  # escalate
        await db.execute(
            "update public.profiles set account_status = 'suspended' where id = $1", author_id)
        action = "account_suspended"
        note_to_poster = "led to an account suspension"

    await db.execute(
        """insert into public.moderation_actions (target_type, target_id, action, admin_id, notes)
           values ($1, $2, $3, $4, $5)""",
        target_type, target_id, action, admin["id"], body.notes,
    )
    await db.execute(
        """update public.reports set status = 'resolved', resolved_at = now()
           where target_type = $1 and target_id = $2 and status in ('open', 'under_review')""",
        target_type, target_id,
    )
    # Poster is only notified now that a human decision has been made.
    if body.action != "escalate":
        await notifications.notify(
            author_id, "moderation_decision",
            {"target_type": target_type, "target_id": str(target_id), "decision": body.action,
             "message": f"Your {target_type} {note_to_poster}."},
            email_subject="An update about your content on Recruit",
        )
    return {"action": action}


@router.get("/moderation/log")
async def moderation_log(limit: int = 50, admin: dict = Depends(require_admin)):
    rows = await db.fetch(
        f"""select ma.*, p.full_name as admin_name
            from public.moderation_actions ma join public.profiles p on p.id = ma.admin_id
            order by ma.created_at desc limit {min(limit, 200)}""")
    return db.rows_to_dicts(rows)


# --- email outbox (closed-beta support tool) --------------------------------------

@router.get("/outbox")
async def admin_outbox(limit: int = 50, admin: dict = Depends(require_admin)):
    """Recent emails the app sent (or recorded, when no email provider is
    configured), including delivery status. Lets the beta operator retrieve
    verification links by hand if delivery fails. Admin-auth only -- unlike
    /api/dev/outbox this is intentionally available in production.

    Note: in-memory, so it resets on restart and only reflects this instance.
    Fine for a single-instance closed beta; remove or persist it for a
    public launch."""
    from ..services import emails
    return emails.outbox(min(limit, 200))


# --- settings -------------------------------------------------------------------

@router.get("/settings")
async def get_settings_admin(admin: dict = Depends(require_admin)):
    rows = await db.fetch("select key, value, updated_at from public.app_settings order by key")
    return db.rows_to_dicts(rows)


@router.put("/settings/{key}")
async def put_setting(key: str, body: SettingIn, admin: dict = Depends(require_admin)):
    await db.execute(
        """insert into public.app_settings (key, value, updated_at) values ($1, $2, now())
           on conflict (key) do update set value = excluded.value, updated_at = now()""",
        key, body.value,
    )
    return {"saved": True}
