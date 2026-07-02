from fastapi import APIRouter, Depends, HTTPException

from .. import db
from ..deps import require_school_admin

router = APIRouter(prefix="/api/school-admin", tags=["school-admin"])


async def _assert_school_admin(user: dict, school_id: str):
    if user["role"] == "platform_admin":
        return
    ok = await db.fetchval(
        "select 1 from public.school_admins where school_id = $1 and profile_id = $2",
        school_id, user["id"],
    )
    if not ok:
        raise HTTPException(403, "Not an admin of this school")


@router.get("/schools")
async def my_schools(user: dict = Depends(require_school_admin)):
    if user["role"] == "platform_admin":
        rows = await db.fetch("select id, name, logo_url, verified from public.schools order by name")
    else:
        rows = await db.fetch(
            """select s.id, s.name, s.logo_url, s.verified from public.school_admins sa
               join public.schools s on s.id = sa.school_id where sa.profile_id = $1""",
            user["id"],
        )
    return db.rows_to_dicts(rows)


@router.get("/schools/{school_id}/dashboard")
async def dashboard(school_id: str, user: dict = Depends(require_school_admin)):
    await _assert_school_admin(user, school_id)
    stats = await db.fetchrow(
        """select
             (select count(*) from public.candidate_school_affiliations where school_id = $1) as students,
             (select count(*) from public.candidate_school_affiliations where school_id = $1 and verified) as verified_students,
             (select count(*) from public.job_school_targets jst
              join public.jobs j on j.id = jst.job_id
              where jst.school_id = $1 and j.status = 'open') as targeted_open_jobs,
             (select count(*) from public.events where school_id = $1 and start_time > now()) as upcoming_events,
             (select count(*) from public.applications a
              join public.candidate_school_affiliations csa on csa.candidate_id = a.candidate_id
              where csa.school_id = $1 and a.applied_at > now() - interval '30 days') as applications_30d""",
        school_id,
    )
    return dict(stats)


@router.get("/schools/{school_id}/students")
async def students(school_id: str, verified: bool | None = None,
                   user: dict = Depends(require_school_admin)):
    await _assert_school_admin(user, school_id)
    conditions = ["csa.school_id = $1"]
    if verified is not None:
        conditions.append("csa.verified" if verified else "not csa.verified")
    rows = await db.fetch(
        f"""select p.id, p.full_name, p.email, p.headline, p.avatar_url, csa.verified,
                   csa.created_at as affiliated_at,
                   (select count(*) from public.applications a where a.candidate_id = p.id) as application_count
            from public.candidate_school_affiliations csa
            join public.profiles p on p.id = csa.candidate_id
            where {' and '.join(conditions)}
            order by csa.verified, p.full_name""",
        school_id,
    )
    return db.rows_to_dicts(rows)


@router.post("/schools/{school_id}/students/{candidate_id}/verify")
async def verify_student(school_id: str, candidate_id: str, verified: bool = True,
                         user: dict = Depends(require_school_admin)):
    await _assert_school_admin(user, school_id)
    res = await db.execute(
        """update public.candidate_school_affiliations set verified = $3
           where school_id = $1 and candidate_id = $2""",
        school_id, candidate_id, verified,
    )
    if res == "UPDATE 0":
        raise HTTPException(404, "Affiliation not found")
    return {"verified": verified}


@router.get("/schools/{school_id}/employers")
async def employer_activity(school_id: str, user: dict = Depends(require_school_admin)):
    """Employers targeting this school's students: their targeted jobs, so
    the school admin can review and revoke access to the student pool."""
    await _assert_school_admin(user, school_id)
    rows = await db.fetch(
        """select j.id as job_id, j.title, j.status, j.created_at, j.applicant_count,
                  c.id as company_id, c.name as company_name, c.logo_url, c.verification_status
           from public.job_school_targets jst
           join public.jobs j on j.id = jst.job_id
           join public.companies c on c.id = j.company_id
           where jst.school_id = $1
           order by j.created_at desc""",
        school_id,
    )
    return db.rows_to_dicts(rows)


@router.delete("/schools/{school_id}/employers/{job_id}")
async def revoke_targeting(school_id: str, job_id: str, user: dict = Depends(require_school_admin)):
    """Revokes a job's access to this school's student pool."""
    await _assert_school_admin(user, school_id)
    res = await db.execute(
        "delete from public.job_school_targets where school_id = $1 and job_id = $2",
        school_id, job_id,
    )
    if res == "DELETE 0":
        raise HTTPException(404, "Targeting not found")
    return {"revoked": True}
