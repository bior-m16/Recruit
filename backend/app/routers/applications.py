from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_candidate, require_company_role
from ..services import feature_gate, notifications

router = APIRouter(prefix="/api/applications", tags=["applications"])

STATUSES = ("applied", "under_review", "interviewing", "offer", "rejected", "withdrawn")
EMPLOYER_SETTABLE = ("under_review", "interviewing", "offer", "rejected")


class ApplyIn(BaseModel):
    job_id: str
    cover_note: str | None = Field(None, max_length=4000)
    answers: dict[str, str] = {}  # question_id -> answer text


class StatusIn(BaseModel):
    status: str


class BulkStatusIn(BaseModel):
    application_ids: list[str] = Field(min_length=1, max_length=100)
    status: str


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("")
async def apply(body: ApplyIn, user: dict = Depends(require_candidate)):
    job = await db.fetchrow(
        """select j.*, c.name as company_name from public.jobs j
           join public.companies c on c.id = j.company_id where j.id = $1""",
        body.job_id,
    )
    if job is None or job["visibility_status"] == "removed":
        raise HTTPException(404, "Job not found")
    # Edge case: posting closed while the candidate had the form open.
    if job["status"] != "open":
        raise HTTPException(409, "This job is no longer accepting applications")
    if job["application_deadline"] is not None and job["application_deadline"] < datetime.now(timezone.utc):
        raise HTTPException(409, "The application deadline for this job has passed")
    if job["visibility"] == "school_targeted":
        eligible = await db.fetchval(
            """select 1 from public.job_school_targets jst
               join public.candidate_school_affiliations csa on csa.school_id = jst.school_id
               where jst.job_id = $1 and csa.candidate_id = $2 and csa.verified""",
            body.job_id, user["id"],
        )
        if not eligible:
            raise HTTPException(403, "This job is only open to students of its target schools")

    dup = await db.fetchval(
        "select 1 from public.applications where job_id = $1 and candidate_id = $2",
        body.job_id, user["id"],
    )
    if dup:
        raise HTTPException(409, "You already applied to this job")

    await feature_gate.ensure_can_apply(user)

    await db.execute(
        "insert into public.candidate_profiles (id) values ($1) on conflict do nothing", user["id"])
    cand = await db.fetchrow("select resume_url from public.candidate_profiles where id = $1", user["id"])

    required = await db.fetch(
        "select id, question_text from public.job_questions where job_id = $1 and is_required",
        body.job_id,
    )
    missing = [r["question_text"] for r in required if not body.answers.get(str(r["id"]), "").strip()]
    if missing:
        raise HTTPException(400, f"Missing required answers: {'; '.join(missing)}")

    row = await db.fetchrow(
        """insert into public.applications (job_id, candidate_id, resume_url_snapshot, cover_note)
           values ($1, $2, $3, $4) returning *""",
        body.job_id, user["id"], cand["resume_url"] if cand else None, body.cover_note,
    )
    valid_question_ids = {str(r["id"]) for r in await db.fetch(
        "select id from public.job_questions where job_id = $1", body.job_id)}
    for question_id, answer in body.answers.items():
        if question_id in valid_question_ids and answer.strip():
            await db.execute(
                """insert into public.application_answers (application_id, job_question_id, answer_text)
                   values ($1, $2, $3) on conflict do nothing""",
                row["id"], question_id, answer.strip(),
            )
    await feature_gate.record_application(user)

    recruiters = await db.fetch(
        """select profile_id from public.company_members
           where company_id = $1 and role in ('owner', 'recruiter')""",
        job["company_id"],
    )
    for r in recruiters:
        await notifications.notify(
            r["profile_id"], "new_application",
            {"application_id": str(row["id"]), "job_id": str(body.job_id),
             "job_title": job["title"], "candidate_name": user["full_name"]},
            email_subject=f"New applicant for {job['title']}",
        )
    return dict(row)


@router.get("/mine")
async def my_applications(user: dict = Depends(require_candidate)):
    rows = await db.fetch(
        """select a.id, a.status, a.applied_at, a.status_updated_at, a.cover_note,
                  j.id as job_id, j.title, j.location, j.status as job_status,
                  c.id as company_id, c.name as company_name, c.logo_url, c.verification_status
           from public.applications a
           join public.jobs j on j.id = a.job_id
           join public.companies c on c.id = j.company_id
           where a.candidate_id = $1
           order by a.applied_at desc""",
        user["id"],
    )
    return db.rows_to_dicts(rows)


@router.post("/{application_id}/withdraw")
async def withdraw(application_id: str, user: dict = Depends(require_candidate)):
    res = await db.execute(
        """update public.applications set status = 'withdrawn'
           where id = $1 and candidate_id = $2 and status not in ('withdrawn', 'rejected')""",
        application_id, user["id"],
    )
    if res == "UPDATE 0":
        raise HTTPException(404, "Application not found or cannot be withdrawn")
    return {"status": "withdrawn"}


# --- employer ATS ---------------------------------------------------------

async def _application_for_staff(application_id: str, user: dict):
    row = await db.fetchrow(
        """select a.*, j.company_id, j.title as job_title
           from public.applications a join public.jobs j on j.id = a.job_id
           where a.id = $1""",
        application_id,
    )
    if row is None:
        raise HTTPException(404, "Application not found")
    await require_company_role(user, row["company_id"])
    return row


@router.get("/job/{job_id}")
async def applicants_for_job(
    job_id: str,
    status: str = "",
    sort: str = "newest",
    user: dict = Depends(get_current_user),
):
    job = await db.fetchrow("select company_id from public.jobs where id = $1", job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    await require_company_role(user, job["company_id"])

    conditions, args = ["a.job_id = $1"], [job_id]
    if status in STATUSES:
        args.append(status)
        conditions.append(f"a.status = ${len(args)}")
    order = {
        "newest": "a.applied_at desc",
        "oldest": "a.applied_at asc",
        "status": "a.status, a.applied_at desc",
    }.get(sort, "a.applied_at desc")

    rows = await db.fetch(
        f"""select a.id, a.status, a.applied_at, a.status_updated_at, a.cover_note,
                   a.resume_url_snapshot,
                   p.id as candidate_id, p.full_name, p.headline, p.avatar_url, p.location,
                   (select count(*) from public.application_notes n where n.application_id = a.id) as note_count
            from public.applications a
            join public.profiles p on p.id = a.candidate_id
            where {' and '.join(conditions)}
            order by {order}""",
        *args,
    )
    pipeline = await db.fetch(
        "select status, count(*) as count from public.applications where job_id = $1 group by status",
        job_id,
    )
    return {"applicants": db.rows_to_dicts(rows),
            "pipeline": {r["status"]: r["count"] for r in pipeline}}


@router.get("/{application_id}")
async def application_detail(application_id: str, user: dict = Depends(get_current_user)):
    row = await db.fetchrow(
        """select a.*, j.company_id, j.title as job_title, p.full_name, p.headline, p.avatar_url
           from public.applications a
           join public.jobs j on j.id = a.job_id
           join public.profiles p on p.id = a.candidate_id
           where a.id = $1""",
        application_id,
    )
    if row is None:
        raise HTTPException(404, "Application not found")
    is_candidate = str(row["candidate_id"]) == str(user["id"])
    if not is_candidate:
        await require_company_role(user, row["company_id"])
    out = dict(row)
    out["answers"] = db.rows_to_dicts(await db.fetch(
        """select aa.answer_text, q.question_text from public.application_answers aa
           join public.job_questions q on q.id = aa.job_question_id
           where aa.application_id = $1 order by q.sort_order""", application_id))
    if not is_candidate:
        out["notes"] = db.rows_to_dicts(await db.fetch(
            """select n.id, n.body, n.created_at, p.full_name as author_name
               from public.application_notes n join public.profiles p on p.id = n.author_id
               where n.application_id = $1 order by n.created_at""", application_id))
    return out


@router.post("/{application_id}/status")
async def set_status(application_id: str, body: StatusIn, user: dict = Depends(get_current_user)):
    if body.status not in EMPLOYER_SETTABLE:
        raise HTTPException(400, f"Employers can set: {', '.join(EMPLOYER_SETTABLE)}")
    row = await _application_for_staff(application_id, user)
    if row["status"] == "withdrawn":
        raise HTTPException(409, "Candidate withdrew this application")
    await db.execute(
        "update public.applications set status = $2 where id = $1", application_id, body.status
    )
    await notifications.notify(
        row["candidate_id"], "application_status_changed",
        {"application_id": str(application_id), "job_title": row["job_title"], "status": body.status},
        email_subject=f"Update on your application for {row['job_title']}",
    )
    return {"status": body.status}


@router.post("/bulk/status")
async def bulk_set_status(body: BulkStatusIn, user: dict = Depends(get_current_user)):
    if body.status not in EMPLOYER_SETTABLE:
        raise HTTPException(400, f"Employers can set: {', '.join(EMPLOYER_SETTABLE)}")
    updated = 0
    for app_id in body.application_ids:
        try:
            row = await _application_for_staff(app_id, user)
        except HTTPException:
            continue
        if row["status"] == "withdrawn":
            continue
        await db.execute(
            "update public.applications set status = $2 where id = $1", app_id, body.status)
        await notifications.notify(
            row["candidate_id"], "application_status_changed",
            {"application_id": str(app_id), "job_title": row["job_title"], "status": body.status},
            email_subject=f"Update on your application for {row['job_title']}",
        )
        updated += 1
    return {"updated": updated}


@router.post("/{application_id}/notes")
async def add_note(application_id: str, body: NoteIn, user: dict = Depends(get_current_user)):
    await _application_for_staff(application_id, user)
    row = await db.fetchrow(
        """insert into public.application_notes (application_id, author_id, body)
           values ($1, $2, $3) returning id, body, created_at""",
        application_id, user["id"], body.body,
    )
    return dict(row)
