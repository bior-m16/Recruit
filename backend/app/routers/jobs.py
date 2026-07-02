from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_company_role
from ..services import feature_gate, moderation
from ..services.cache import get_cache

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

EMPLOYMENT_TYPES = ("full_time", "part_time", "internship", "contract", "temporary")
WORK_MODES = ("onsite", "remote", "hybrid")


class JobIn(BaseModel):
    company_id: str
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=20000)
    qualifications: str | None = Field(None, max_length=8000)
    location: str | None = Field(None, max_length=200)
    work_mode: str = Field("onsite", pattern="^(onsite|remote|hybrid)$")
    employment_type: str
    pay_min: float | None = Field(None, ge=0)
    pay_max: float | None = Field(None, ge=0)
    pay_currency: str = Field("USD", max_length=3)
    visibility: str = Field("public", pattern="^(public|school_targeted)$")
    target_school_ids: list[str] = []
    application_deadline: datetime | None = None
    is_featured: bool = False
    questions: list[dict] = []


class JobUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=200)
    description: str | None = Field(None, min_length=10, max_length=20000)
    qualifications: str | None = None
    location: str | None = None
    work_mode: str | None = Field(None, pattern="^(onsite|remote|hybrid)$")
    employment_type: str | None = None
    pay_min: float | None = None
    pay_max: float | None = None
    application_deadline: datetime | None = None
    is_featured: bool | None = None


JOB_CARD_SELECT = """
    select j.id, j.title, j.location, j.work_mode, j.employment_type,
           j.pay_min, j.pay_max, j.pay_currency, j.status, j.visibility,
           j.application_deadline, j.is_featured, j.created_at, j.applicant_count,
           c.id as company_id, c.name as company_name, c.logo_url,
           c.verification_status
    from public.jobs j
    join public.companies c on c.id = j.company_id
"""


@router.get("/search")
async def search_jobs(
    request: Request,
    q: str = "",
    location: str = "",
    work_mode: str = "",
    employment_type: str = "",
    industry: str = "",
    pay_min: float | None = None,
    posted_within_days: int | None = None,
    company_id: str = "",
    sort: str = "relevance",
    limit: int = 20,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    """Candidate-facing search. Postgres FTS + trigram fallback; results for
    popular parameter combinations are cached briefly (Redis, in-memory
    fallback) so repeat queries skip Postgres entirely."""
    limit = min(limit, 50)
    cache = await get_cache()
    cache_key = "jobs:search:" + repr((q, location, work_mode, employment_type, industry,
                                       pay_min, posted_within_days, company_id, sort, limit,
                                       offset, str(user["id"])))
    cached = await cache.get(cache_key)
    if cached is not None:
        return cached

    conditions = [
        "j.status = 'open'",
        "j.visibility_status = 'normal'",
        """(j.visibility = 'public' or exists (
              select 1 from public.job_school_targets jst
              join public.candidate_school_affiliations csa on csa.school_id = jst.school_id
              where jst.job_id = j.id and csa.candidate_id = $1 and csa.verified))""",
    ]
    args = [user["id"]]

    def arg(v):
        args.append(v)
        return f"${len(args)}"

    # NB: must never be a bare integer literal -- Postgres reads those as
    # output-column ordinals in ORDER BY ("position 0 is not in select list").
    rank = "0.0::float"
    if q.strip():
        qp = arg(q)
        conditions.append(
            f"(j.search_vector @@ plainto_tsquery('english', {qp})"
            f" or j.title % {qp} or j.title ilike {arg('%' + q + '%')})"
        )
        rank = f"ts_rank(j.search_vector, plainto_tsquery('english', {qp}))"
    if location:
        conditions.append(f"j.location ilike {arg('%' + location + '%')}")
    if work_mode in WORK_MODES:
        conditions.append(f"j.work_mode = {arg(work_mode)}")
    if employment_type in EMPLOYMENT_TYPES:
        conditions.append(f"j.employment_type = {arg(employment_type)}")
    if industry:
        conditions.append(f"c.industry = {arg(industry)}")
    if pay_min is not None:
        conditions.append(f"coalesce(j.pay_max, j.pay_min) >= {arg(pay_min)}")
    if posted_within_days:
        conditions.append(f"j.created_at > now() - make_interval(days => {arg(posted_within_days)})")
    if company_id:
        conditions.append(f"j.company_id = {arg(company_id)}")

    order = {
        "newest": "j.created_at desc",
        "pay": "coalesce(j.pay_max, j.pay_min) desc nulls last",
        "relevance": f"j.is_featured desc, {rank} desc, j.created_at desc",
    }.get(sort, "j.created_at desc")

    rows = await db.fetch(
        f"""{JOB_CARD_SELECT}
            where {' and '.join(conditions)}
            order by {order}
            limit {limit} offset {max(offset, 0)}""",
        *args,
    )
    result = {"jobs": db.rows_to_dicts(rows), "limit": limit, "offset": offset}
    await cache.set(cache_key, result, ttl_seconds=45)
    return result


@router.get("/saved")
async def saved_jobs(user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        f"""{JOB_CARD_SELECT}
            join public.saved_jobs sj on sj.job_id = j.id
            where sj.candidate_id = $1
            order by sj.saved_at desc""",
        user["id"],
    )
    return db.rows_to_dicts(rows)


@router.get("/mine")
async def my_company_jobs(company_id: str, user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id)
    rows = await db.fetch(
        """select j.*, c.name as company_name, c.verification_status
           from public.jobs j join public.companies c on c.id = j.company_id
           where j.company_id = $1
           order by (j.status = 'open') desc, j.created_at desc""",
        company_id,
    )
    return db.rows_to_dicts(rows)


@router.get("/{job_id}")
async def get_job(job_id: str, user: dict = Depends(get_current_user)):
    row = await db.fetchrow(
        """select j.*, c.name as company_name, c.logo_url, c.verification_status,
                  c.industry, c.size, c.website
           from public.jobs j join public.companies c on c.id = j.company_id
           where j.id = $1""",
        job_id,
    )
    if row is None:
        raise HTTPException(404, "Job not found")
    job = dict(row)

    member = await db.fetchrow(
        "select role from public.company_members where company_id = $1 and profile_id = $2",
        job["company_id"], user["id"],
    )
    is_staff = member is not None or user["role"] == "platform_admin"

    if job["visibility_status"] == "removed" and not is_staff:
        raise HTTPException(404, "Job not found")
    if job["status"] != "open" and not is_staff:
        # Closed/draft jobs stay reachable so candidates with an existing
        # application can still see what they applied to.
        applied = await db.fetchval(
            "select 1 from public.applications where job_id = $1 and candidate_id = $2",
            job_id, user["id"],
        )
        if not applied and job["status"] == "draft":
            raise HTTPException(404, "Job not found")

    if not is_staff:
        await db.execute("update public.jobs set view_count = view_count + 1 where id = $1", job_id)

    job["questions"] = db.rows_to_dicts(await db.fetch(
        "select * from public.job_questions where job_id = $1 order by sort_order", job_id))
    job["saved"] = bool(await db.fetchval(
        "select 1 from public.saved_jobs where candidate_id = $1 and job_id = $2",
        user["id"], job_id))
    app_row = await db.fetchrow(
        "select id, status, applied_at from public.applications where job_id = $1 and candidate_id = $2",
        job_id, user["id"])
    job["my_application"] = dict(app_row) if app_row else None
    job["target_schools"] = db.rows_to_dicts(await db.fetch(
        """select s.id, s.name from public.job_school_targets jst
           join public.schools s on s.id = jst.school_id where jst.job_id = $1""", job_id))
    job["is_staff"] = is_staff
    return job


@router.post("")
async def create_job(body: JobIn, user: dict = Depends(get_current_user)):
    await require_company_role(user, body.company_id, ("owner", "recruiter"))
    if body.employment_type not in EMPLOYMENT_TYPES:
        raise HTTPException(400, f"employment_type must be one of {EMPLOYMENT_TYPES}")
    if body.pay_min is not None and body.pay_max is not None and body.pay_min > body.pay_max:
        raise HTTPException(400, "pay_min cannot exceed pay_max")
    if body.visibility == "school_targeted" and not body.target_school_ids:
        raise HTTPException(400, "School-targeted jobs need at least one target school")
    if body.is_featured:
        await feature_gate.ensure_can_feature_listing(user, body.company_id)

    row = await db.fetchrow(
        """insert into public.jobs
             (company_id, title, description, qualifications, location, work_mode,
              employment_type, pay_min, pay_max, pay_currency, visibility,
              application_deadline, is_featured, created_by, status)
           values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, 'draft')
           returning *""",
        body.company_id, body.title, body.description, body.qualifications,
        body.location, body.work_mode, body.employment_type, body.pay_min, body.pay_max,
        body.pay_currency.upper(), body.visibility, body.application_deadline,
        body.is_featured, user["id"],
    )
    job = dict(row)
    for school_id in body.target_school_ids:
        await db.execute(
            """insert into public.job_school_targets (job_id, school_id)
               values ($1, $2) on conflict do nothing""",
            job["id"], school_id,
        )
    for i, question in enumerate(body.questions):
        await db.execute(
            """insert into public.job_questions (job_id, question_text, question_type, is_required, sort_order)
               values ($1, $2, $3, $4, $5)""",
            job["id"], question.get("question_text", ""),
            question.get("question_type", "short_text"),
            bool(question.get("is_required", True)), i,
        )

    reason = await moderation.check_content(f"{body.title} {body.description}")
    if reason:
        await moderation.auto_limit("job", job["id"], reason)

    await (await get_cache()).delete_prefix("jobs:search:")
    return job


@router.put("/{job_id}")
async def update_job(job_id: str, body: JobUpdate, user: dict = Depends(get_current_user)):
    job = await db.fetchrow("select company_id, is_featured from public.jobs where id = $1", job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    await require_company_role(user, job["company_id"], ("owner", "recruiter"))
    fields = body.model_dump(exclude_none=True)
    if not fields:
        return {"updated": False}
    if fields.get("employment_type") and fields["employment_type"] not in EMPLOYMENT_TYPES:
        raise HTTPException(400, f"employment_type must be one of {EMPLOYMENT_TYPES}")
    if fields.get("is_featured") and not job["is_featured"]:
        await feature_gate.ensure_can_feature_listing(user, job["company_id"])
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
    await db.execute(f"update public.jobs set {sets} where id = $1", job_id, *fields.values())
    await (await get_cache()).delete_prefix("jobs:search:")
    return {"updated": True}


@router.post("/{job_id}/status")
async def set_job_status(job_id: str, status: str, user: dict = Depends(get_current_user)):
    """Open (publish/republish), close, or move back to draft."""
    if status not in ("draft", "open", "closed"):
        raise HTTPException(400, "status must be draft, open or closed")
    job = await db.fetchrow("select company_id, status from public.jobs where id = $1", job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    await require_company_role(user, job["company_id"], ("owner", "recruiter"))
    if status == "open" and job["status"] != "open":
        await feature_gate.ensure_can_open_job(user, job["company_id"])
    await db.execute("update public.jobs set status = $2 where id = $1", job_id, status)
    await (await get_cache()).delete_prefix("jobs:search:")
    return {"status": status}


@router.post("/{job_id}/save")
async def save_job(job_id: str, user: dict = Depends(get_current_user)):
    exists = await db.fetchval("select 1 from public.jobs where id = $1", job_id)
    if not exists:
        raise HTTPException(404, "Job not found")
    await db.execute(
        "insert into public.candidate_profiles (id) values ($1) on conflict do nothing", user["id"])
    await db.execute(
        "insert into public.saved_jobs (candidate_id, job_id) values ($1, $2) on conflict do nothing",
        user["id"], job_id,
    )
    return {"saved": True}


@router.delete("/{job_id}/save")
async def unsave_job(job_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        "delete from public.saved_jobs where candidate_id = $1 and job_id = $2",
        user["id"], job_id,
    )
    return {"saved": False}
