from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_candidate
from ..services import feature_gate

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(None, max_length=120)
    headline: str | None = Field(None, max_length=200)
    bio: str | None = Field(None, max_length=4000)
    location: str | None = Field(None, max_length=120)
    avatar_url: str | None = None
    notification_prefs: dict | None = None


class CandidateUpdate(BaseModel):
    open_to_work: bool | None = None
    portfolio_urls: list[str] | None = None
    resume_url: str | None = None


class EducationIn(BaseModel):
    school_id: str | None = None
    school_name: str | None = Field(None, max_length=200)
    degree: str | None = Field(None, max_length=120)
    field_of_study: str | None = Field(None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool = False


class ExperienceIn(BaseModel):
    company_name: str = Field(max_length=200)
    title: str = Field(max_length=200)
    location: str | None = Field(None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool = False
    description: str | None = Field(None, max_length=4000)


class PreferencesIn(BaseModel):
    desired_roles: list[str] = []
    desired_locations: list[str] = []
    min_salary: float | None = None
    max_salary: float | None = None
    industries: list[str] = []
    employment_types: list[str] = []
    remote_ok: bool = False


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    proficiency: str | None = Field(None, pattern="^(beginner|intermediate|advanced|expert)$")


@router.put("/me")
async def update_me(body: ProfileUpdate, user: dict = Depends(get_current_user)):
    fields = body.model_dump(exclude_none=True)
    if not fields:
        return {"updated": False}
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
    await db.execute(
        f"update public.profiles set {sets} where id = $1", user["id"], *fields.values()
    )
    return {"updated": True}


@router.put("/me/candidate")
async def update_candidate(body: CandidateUpdate, user: dict = Depends(require_candidate)):
    fields = body.model_dump(exclude_none=True)
    if not fields:
        return {"updated": False}
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
    await db.execute(
        f"update public.candidate_profiles set {sets} where id = $1", user["id"], *fields.values()
    )
    return {"updated": True}


@router.get("/{profile_id}")
async def get_profile(profile_id: str, user: dict = Depends(get_current_user)):
    profile = await db.fetchrow(
        """select id, role, full_name, headline, bio, avatar_url, location, created_at
           from public.profiles where id = $1 and account_status = 'active'""",
        profile_id,
    )
    if profile is None:
        raise HTTPException(404, "Profile not found")

    blocked = await db.fetchval(
        "select public.is_blocked_between($1, $2)", user["id"], profile_id
    )
    if blocked and str(profile_id) != str(user["id"]):
        raise HTTPException(404, "Profile not found")

    out = dict(profile)

    if str(profile_id) != str(user["id"]):
        await db.execute(
            "insert into public.profile_views (viewer_id, viewed_id) values ($1, $2)",
            user["id"], profile_id,
        )

    if profile["role"] == "candidate":
        cand = await db.fetchrow("select * from public.candidate_profiles where id = $1", profile_id)
        if cand:
            out["candidate"] = dict(cand)
            # Resume pointer is only exposed to the owner; employers get the
            # file through the application flow instead.
            if str(profile_id) != str(user["id"]) and user["role"] != "platform_admin":
                out["candidate"]["resume_url"] = None
        out["education"] = db.rows_to_dicts(await db.fetch(
            """select eh.*, s.name as school_directory_name, s.logo_url as school_logo
               from public.education_history eh
               left join public.schools s on s.id = eh.school_id
               where eh.candidate_id = $1 order by eh.start_date desc nulls last""", profile_id))
        out["experience"] = db.rows_to_dicts(await db.fetch(
            """select * from public.work_experiences where candidate_id = $1
               order by is_current desc, start_date desc nulls last""", profile_id))
        out["skills"] = db.rows_to_dicts(await db.fetch(
            """select s.id, s.name, cs.proficiency,
                      count(se.endorser_id) as endorsement_count,
                      bool_or(se.endorser_id = $2) as endorsed_by_me
               from public.candidate_skills cs
               join public.skills s on s.id = cs.skill_id
               left join public.skill_endorsements se
                 on se.candidate_id = cs.candidate_id and se.skill_id = cs.skill_id
               where cs.candidate_id = $1
               group by s.id, s.name, cs.proficiency
               order by endorsement_count desc, s.name""", profile_id, user["id"]))
        out["affiliations"] = db.rows_to_dicts(await db.fetch(
            """select csa.school_id, csa.verified, s.name, s.logo_url
               from public.candidate_school_affiliations csa
               join public.schools s on s.id = csa.school_id
               where csa.candidate_id = $1""", profile_id))
    elif profile["role"] == "employer":
        out["companies"] = db.rows_to_dicts(await db.fetch(
            """select c.id, c.name, c.logo_url, c.verification_status, cm.role as member_role
               from public.company_members cm join public.companies c on c.id = cm.company_id
               where cm.profile_id = $1""", profile_id))

    conn = await db.fetchrow(
        """select id, status, requester_id from public.connections
           where (requester_id = $1 and addressee_id = $2)
              or (requester_id = $2 and addressee_id = $1)""",
        user["id"], profile_id,
    )
    out["connection"] = dict(conn) if conn else None
    out["connection_count"] = await db.fetchval(
        """select count(*) from public.connections
           where status = 'accepted' and (requester_id = $1 or addressee_id = $1)""", profile_id)
    return out


# --- education ---------------------------------------------------------------

@router.post("/me/education")
async def add_education(body: EducationIn, user: dict = Depends(require_candidate)):
    if body.school_id is None and not body.school_name:
        raise HTTPException(400, "Provide school_id or school_name")
    row = await db.fetchrow(
        """insert into public.education_history
             (candidate_id, school_id, school_name, degree, field_of_study, start_date, end_date, is_current)
           values ($1, $2, $3, $4, $5, $6, $7, $8) returning *""",
        user["id"], body.school_id, body.school_name, body.degree,
        body.field_of_study, body.start_date, body.end_date, body.is_current,
    )
    # Selecting a directory school also creates an (unverified) affiliation,
    # which the school admin can verify later.
    if body.school_id:
        await db.execute(
            """insert into public.candidate_school_affiliations (candidate_id, school_id)
               values ($1, $2) on conflict do nothing""",
            user["id"], body.school_id,
        )
    return dict(row)


@router.delete("/me/education/{entry_id}")
async def delete_education(entry_id: str, user: dict = Depends(require_candidate)):
    res = await db.execute(
        "delete from public.education_history where id = $1 and candidate_id = $2",
        entry_id, user["id"],
    )
    if res == "DELETE 0":
        raise HTTPException(404, "Entry not found")
    return {"deleted": True}


# --- work experience ---------------------------------------------------------

@router.post("/me/experience")
async def add_experience(body: ExperienceIn, user: dict = Depends(require_candidate)):
    row = await db.fetchrow(
        """insert into public.work_experiences
             (candidate_id, company_name, title, location, start_date, end_date, is_current, description)
           values ($1, $2, $3, $4, $5, $6, $7, $8) returning *""",
        user["id"], body.company_name, body.title, body.location,
        body.start_date, body.end_date, body.is_current, body.description,
    )
    return dict(row)


@router.delete("/me/experience/{entry_id}")
async def delete_experience(entry_id: str, user: dict = Depends(require_candidate)):
    res = await db.execute(
        "delete from public.work_experiences where id = $1 and candidate_id = $2",
        entry_id, user["id"],
    )
    if res == "DELETE 0":
        raise HTTPException(404, "Entry not found")
    return {"deleted": True}


# --- skills & endorsements ----------------------------------------------------

@router.post("/me/skills")
async def add_skill(body: SkillIn, user: dict = Depends(require_candidate)):
    skill_id = await db.fetchval(
        """insert into public.skills (name) values (initcap($1))
           on conflict (name) do update set name = excluded.name returning id""",
        body.name.strip(),
    )
    await db.execute(
        """insert into public.candidate_skills (candidate_id, skill_id, proficiency)
           values ($1, $2, $3)
           on conflict (candidate_id, skill_id) do update set proficiency = excluded.proficiency""",
        user["id"], skill_id, body.proficiency,
    )
    return {"skill_id": str(skill_id)}


@router.delete("/me/skills/{skill_id}")
async def remove_skill(skill_id: str, user: dict = Depends(require_candidate)):
    await db.execute(
        "delete from public.candidate_skills where candidate_id = $1 and skill_id = $2",
        user["id"], skill_id,
    )
    return {"deleted": True}


@router.post("/{profile_id}/skills/{skill_id}/endorse")
async def endorse_skill(profile_id: str, skill_id: str, user: dict = Depends(get_current_user)):
    if str(profile_id) == str(user["id"]):
        raise HTTPException(400, "You can't endorse your own skill")
    has_skill = await db.fetchval(
        "select 1 from public.candidate_skills where candidate_id = $1 and skill_id = $2",
        profile_id, skill_id,
    )
    if not has_skill:
        raise HTTPException(404, "Skill not on this profile")
    await db.execute(
        """insert into public.skill_endorsements (candidate_id, skill_id, endorser_id)
           values ($1, $2, $3) on conflict do nothing""",
        profile_id, skill_id, user["id"],
    )
    return {"endorsed": True}


@router.delete("/{profile_id}/skills/{skill_id}/endorse")
async def unendorse_skill(profile_id: str, skill_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        """delete from public.skill_endorsements
           where candidate_id = $1 and skill_id = $2 and endorser_id = $3""",
        profile_id, skill_id, user["id"],
    )
    return {"deleted": True}


# --- preferences ---------------------------------------------------------------

@router.get("/me/preferences")
async def get_preferences(user: dict = Depends(require_candidate)):
    row = await db.fetchrow(
        "select * from public.candidate_preferences where candidate_id = $1", user["id"]
    )
    return dict(row) if row else None


@router.put("/me/preferences")
async def set_preferences(body: PreferencesIn, user: dict = Depends(require_candidate)):
    await db.execute(
        """insert into public.candidate_preferences
             (candidate_id, desired_roles, desired_locations, min_salary, max_salary,
              industries, employment_types, remote_ok)
           values ($1, $2, $3, $4, $5, $6, $7, $8)
           on conflict (candidate_id) do update set
             desired_roles = excluded.desired_roles,
             desired_locations = excluded.desired_locations,
             min_salary = excluded.min_salary,
             max_salary = excluded.max_salary,
             industries = excluded.industries,
             employment_types = excluded.employment_types,
             remote_ok = excluded.remote_ok""",
        user["id"], body.desired_roles, body.desired_locations, body.min_salary,
        body.max_salary, body.industries, body.employment_types, body.remote_ok,
    )
    return {"saved": True}


# --- who viewed my profile (premium) -------------------------------------------

@router.get("/me/viewers")
async def profile_viewers(user: dict = Depends(get_current_user)):
    feature_gate.ensure_can_view_profile_viewers(user)
    rows = await db.fetch(
        """select distinct on (pv.viewer_id)
                  pv.viewer_id, pv.viewed_at, p.full_name, p.headline, p.avatar_url, p.role
           from public.profile_views pv
           join public.profiles p on p.id = pv.viewer_id
           where pv.viewed_id = $1
           order by pv.viewer_id, pv.viewed_at desc""",
        user["id"],
    )
    viewers = sorted(db.rows_to_dicts(rows), key=lambda r: r["viewed_at"], reverse=True)
    return {"viewers": viewers[:50], "total": len(viewers)}
