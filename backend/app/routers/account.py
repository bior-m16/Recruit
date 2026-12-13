"""Self-serve account management: download my data, delete my account.

Export returns a zip with `data.json` (everything the platform stores about
the user, in readable form) plus the files they uploaded. Deletion is
permanent: it removes auth.users, which cascades through every table that
belongs to the user (see migration 20261209000001 for the rows that are
kept but detached).
"""
import io
import json
import logging
import shutil
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from .. import db
from ..deps import get_current_user
from ..rate_limit import rate_limit
from ..security import verify_password
from ..services import emails
from ..services.storage import storage

logger = logging.getLogger("recruit.account")

router = APIRouter(prefix="/api/account", tags=["account"])

# Buckets whose objects live under "<bucket>/<user_id>/..." and belong to the
# user (company logos are keyed by company, so they stay with the company).
USER_BUCKETS = ("resumes", "avatars")

# (section name, query). Every query takes the user id as $1.
_EXPORT_QUERIES: list[tuple[str, str]] = [
    ("account",
     """select id, email, created_at, email_confirmed_at
        from auth.users where id = $1"""),
    ("profile",
     """select id, email, role, full_name, headline, bio, avatar_url, location,
               account_status, subscription_status, trial_ends_at, notification_prefs,
               created_at, updated_at
        from public.profiles where id = $1"""),
    ("candidate_profile", "select * from public.candidate_profiles where id = $1"),
    ("candidate_preferences", "select * from public.candidate_preferences where candidate_id = $1"),
    ("skills",
     """select s.name as skill, cs.proficiency, cs.created_at
        from public.candidate_skills cs join public.skills s on s.id = cs.skill_id
        where cs.candidate_id = $1 order by s.name"""),
    ("work_experience",
     "select * from public.work_experiences where candidate_id = $1 order by start_date desc nulls last"),
    ("education",
     "select * from public.education_history where candidate_id = $1 order by start_date desc nulls last"),
    ("school_affiliations",
     """select sc.name as school, a.verified, a.created_at
        from public.candidate_school_affiliations a join public.schools sc on sc.id = a.school_id
        where a.candidate_id = $1"""),
    ("applications",
     """select a.id, j.title as job_title, c.name as company, a.status, a.cover_note,
               a.resume_url_snapshot, a.applied_at, a.status_updated_at,
               coalesce((select json_agg(json_build_object(
                           'question', q.question_text, 'answer', aa.answer_text)
                           order by q.sort_order)
                         from public.application_answers aa
                         join public.job_questions q on q.id = aa.job_question_id
                         where aa.application_id = a.id), '[]'::json) as answers
        from public.applications a
        join public.jobs j on j.id = a.job_id
        join public.companies c on c.id = j.company_id
        where a.candidate_id = $1 order by a.applied_at desc"""),
    ("saved_jobs",
     """select j.title as job_title, c.name as company, sj.saved_at
        from public.saved_jobs sj join public.jobs j on j.id = sj.job_id
        join public.companies c on c.id = j.company_id
        where sj.candidate_id = $1 order by sj.saved_at desc"""),
    ("saved_searches", "select * from public.saved_searches where profile_id = $1"),
    ("job_recommendations",
     """select j.title as job_title, r.score, r.generated_at, r.dismissed
        from public.job_recommendations r join public.jobs j on j.id = r.job_id
        where r.candidate_id = $1 order by r.generated_at desc"""),
    ("skill_endorsements_received",
     """select s.name as skill, p.full_name as endorsed_by, e.created_at
        from public.skill_endorsements e join public.skills s on s.id = e.skill_id
        join public.profiles p on p.id = e.endorser_id
        where e.candidate_id = $1"""),
    ("skill_endorsements_given",
     """select s.name as skill, p.full_name as endorsed, e.created_at
        from public.skill_endorsements e join public.skills s on s.id = e.skill_id
        join public.profiles p on p.id = e.candidate_id
        where e.endorser_id = $1"""),
    ("posts", "select * from public.posts where author_profile_id = $1 order by created_at desc"),
    ("comments",
     "select * from public.post_comments where author_profile_id = $1 order by created_at desc"),
    ("liked_posts", "select post_id, created_at from public.post_likes where profile_id = $1"),
    ("connections",
     """select p.full_name as name, c.status,
               case when c.requester_id = $1 then 'sent' else 'received' end as direction,
               c.created_at, c.responded_at
        from public.connections c
        join public.profiles p on p.id = case when c.requester_id = $1
                                              then c.addressee_id else c.requester_id end
        where $1 in (c.requester_id, c.addressee_id) order by c.created_at"""),
    ("blocked_users",
     """select p.full_name as name, b.created_at
        from public.blocks b join public.profiles p on p.id = b.blocked_id
        where b.blocker_id = $1"""),
    ("followed_companies",
     """select c.name as company, f.created_at
        from public.company_follows f join public.companies c on c.id = f.company_id
        where f.profile_id = $1"""),
    ("messages",
     """select m.conversation_id, coalesce(p.full_name, 'Deleted user') as sender,
               (m.sender_id = $1) as sent_by_me, m.content, m.sent_at, m.read_at
        from public.messages m
        join public.conversation_participants cp
          on cp.conversation_id = m.conversation_id and cp.profile_id = $1
        left join public.profiles p on p.id = m.sender_id
        order by m.conversation_id, m.sent_at"""),
    ("event_rsvps",
     """select e.title as event, e.start_time, r.rsvp_status, r.created_at
        from public.event_rsvps r join public.events e on e.id = r.event_id
        where r.profile_id = $1 order by e.start_time desc"""),
    ("events_created", "select * from public.events where created_by = $1"),
    ("company_memberships",
     """select c.name as company, m.role, m.created_at
        from public.company_members m join public.companies c on c.id = m.company_id
        where m.profile_id = $1"""),
    ("jobs_posted",
     """select j.id, j.title, c.name as company, j.status, j.created_at
        from public.jobs j join public.companies c on c.id = j.company_id
        where j.created_by = $1 order by j.created_at desc"""),
    ("application_notes_written",
     "select application_id, body, created_at from public.application_notes where author_id = $1"),
    ("school_admin_roles",
     """select sc.name as school, sa.role, sa.created_at
        from public.school_admins sa join public.schools sc on sc.id = sa.school_id
        where sa.profile_id = $1"""),
    ("profiles_viewed",
     """select p.full_name as name, v.viewed_at
        from public.profile_views v join public.profiles p on p.id = v.viewed_id
        where v.viewer_id = $1 order by v.viewed_at desc"""),
    # Who viewed the user is the viewers' data too; share only the count.
    ("profile_view_count", "select count(*) as views from public.profile_views where viewed_id = $1"),
    ("reports_filed",
     "select target_type, target_id, reason, details, status, created_at from public.reports where reporter_id = $1"),
    ("notifications",
     "select type, payload, read_at, created_at from public.notifications where profile_id = $1 order by created_at desc"),
    ("feature_usage", "select feature_key, count, period_start from public.feature_usage where profile_id = $1"),
]

# Sections that are a single row rather than a list.
_SINGLE = {"account", "profile", "candidate_profile", "candidate_preferences", "profile_view_count"}


async def collect_user_data(user_id) -> dict:
    out: dict = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "format_version": 1,
    }
    for name, query in _EXPORT_QUERIES:
        rows = db.rows_to_dicts(await db.fetch(query, user_id))
        out[name] = (rows[0] if rows else None) if name in _SINGLE else rows
    return out


def _user_files(user_id: str):
    """Yields (storage key, path) for every file the user uploaded."""
    for bucket in USER_BUCKETS:
        folder = storage.root / bucket / user_id
        if folder.is_dir():
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    yield f"{bucket}/{user_id}/{path.relative_to(folder).as_posix()}", path


@router.get("/export", dependencies=[Depends(rate_limit("account_export", 5, 3600))])
async def export_my_data(user: dict = Depends(get_current_user)):
    data = await collect_user_data(user["id"])
    user_id = str(user["id"])
    files = list(_user_files(user_id))
    data["uploaded_files"] = [f"files/{key}" for key, _ in files]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("data.json", json.dumps(data, indent=2, default=str))
        for key, path in files:
            zf.write(path, f"files/{key}")
        zf.writestr("README.txt", (
            "Your Recruit data export.\n\n"
            "data.json  everything Recruit stores about your account, grouped by section\n"
            "files/     resumes and photos you uploaded\n"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(
        buf.getvalue(), media_type="application/zip",
        headers={"content-disposition": f'attachment; filename="recruit-data-{stamp}.zip"'},
    )


class DeleteAccountIn(BaseModel):
    password: str
    confirm: str


@router.post("/delete", dependencies=[Depends(rate_limit("account_delete", 10, 3600))])
async def delete_my_account(body: DeleteAccountIn, user: dict = Depends(get_current_user)):
    if body.confirm.strip().upper() != "DELETE":
        raise HTTPException(400, 'Type DELETE to confirm')
    hashed = await db.fetchval("select encrypted_password from auth.users where id = $1", user["id"])
    if not verify_password(body.password, hashed or ""):
        raise HTTPException(403, "Incorrect password")
    if user["role"] == "platform_admin":
        # Moderation history references admins; removing one is an ops task.
        raise HTTPException(403, "Platform admin accounts can't be deleted from Settings")

    # A company must keep an owner while other people still work in it.
    stranded = await db.fetch(
        """select c.name from public.company_members me
           join public.companies c on c.id = me.company_id
           where me.profile_id = $1 and me.role = 'owner'
             and not exists (select 1 from public.company_members o
                             where o.company_id = me.company_id and o.profile_id <> $1
                               and o.role = 'owner')
             and exists (select 1 from public.company_members o
                         where o.company_id = me.company_id and o.profile_id <> $1)""",
        user["id"])
    if stranded:
        names = ", ".join(r["name"] for r in stranded)
        raise HTTPException(409, {
            "code": "transfer_ownership",
            "message": f"Make another member an owner of {names} before deleting your account.",
        })

    async with db.pool().acquire() as conn, conn.transaction():
        # Companies left with no one to manage them stop taking applications.
        await conn.execute(
            """update public.jobs set status = 'closed'
               where status = 'open' and company_id in (
                 select me.company_id from public.company_members me
                 where me.profile_id = $1
                   and not exists (select 1 from public.company_members o
                                   where o.company_id = me.company_id and o.profile_id <> $1))""",
            user["id"])
        # One-to-one threads would be left with a single participant and
        # vanish from the other person's inbox anyway; group threads keep
        # everyone else's messages.
        await conn.execute(
            """delete from public.conversations c
               where not c.is_group and exists (
                 select 1 from public.conversation_participants cp
                 where cp.conversation_id = c.id and cp.profile_id = $1)""",
            user["id"])
        await conn.execute("delete from public.messages where sender_id = $1", user["id"])
        # Cascades to profiles and everything keyed on them.
        await conn.execute("delete from auth.users where id = $1", user["id"])

    for bucket in USER_BUCKETS:
        shutil.rmtree(storage.root / bucket / str(user["id"]), ignore_errors=True)

    logger.info("account %s deleted by its owner", user["id"])
    await emails.send(
        user["email"], "Your Recruit account has been deleted",
        "Your Recruit account and the data tied to it have been permanently deleted. "
        "If you didn't do this, reply to this email right away.",
        category="account")
    return {"deleted": True}
