from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_company_role, require_employer
from ..services import notifications

router = APIRouter(prefix="/api/companies", tags=["companies"])

SIZES = ("1-10", "11-50", "51-200", "201-500", "501-1000", "1001-5000", "5000+")


class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=8000)
    website: str | None = Field(None, max_length=300)
    industry: str | None = Field(None, max_length=120)
    size: str | None = None
    logo_url: str | None = None


class MemberIn(BaseModel):
    email: str
    role: str = Field(pattern="^(owner|recruiter|member)$")


class VerificationSubmitIn(BaseModel):
    note: str = Field(min_length=10, max_length=4000)
    documents: list[str] = []


def _slugify(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


@router.post("")
async def create_company(body: CompanyIn, user: dict = Depends(require_employer)):
    if body.size is not None and body.size not in SIZES:
        raise HTTPException(400, f"size must be one of {SIZES}")
    slug = _slugify(body.name)
    taken = await db.fetchval("select 1 from public.companies where slug = $1", slug)
    if taken:
        slug = f"{slug}-{user['id'].hex[:6] if hasattr(user['id'], 'hex') else str(user['id'])[:6]}"
    row = await db.fetchrow(
        """insert into public.companies (name, slug, description, website, industry, size, logo_url, created_by)
           values ($1, $2, $3, $4, $5, $6, $7, $8) returning *""",
        body.name, slug, body.description, body.website, body.industry, body.size,
        body.logo_url, user["id"],
    )
    return dict(row)


@router.get("")
async def list_companies(q: str = "", industry: str = "", limit: int = 20, offset: int = 0):
    limit = min(limit, 50)
    conditions, args = ["true"], []

    def arg(v):
        args.append(v)
        return f"${len(args)}"

    if q:
        conditions.append(f"(c.name ilike {arg('%' + q + '%')} or c.search_vector @@ plainto_tsquery('english', {arg(q)}))")
    if industry:
        conditions.append(f"c.industry = {arg(industry)}")
    rows = await db.fetch(
        f"""select c.id, c.name, c.slug, c.logo_url, c.industry, c.size, c.verification_status,
                   (select count(*) from public.company_follows f where f.company_id = c.id) as follower_count,
                   (select count(*) from public.jobs j where j.company_id = c.id and j.status = 'open') as open_jobs
            from public.companies c
            where {' and '.join(conditions)}
            order by follower_count desc, c.created_at desc
            limit {min(limit, 50)} offset {max(offset, 0)}""",
        *args,
    )
    return db.rows_to_dicts(rows)


@router.get("/{company_id}")
async def get_company(company_id: str, user: dict = Depends(get_current_user)):
    row = await db.fetchrow("select * from public.companies where id = $1", company_id)
    if row is None:
        raise HTTPException(404, "Company not found")
    out = dict(row)
    out["follower_count"] = await db.fetchval(
        "select count(*) from public.company_follows where company_id = $1", company_id)
    out["following"] = bool(await db.fetchval(
        "select 1 from public.company_follows where company_id = $1 and profile_id = $2",
        company_id, user["id"]))
    out["members"] = db.rows_to_dicts(await db.fetch(
        """select cm.role as member_role, p.id, p.full_name, p.headline, p.avatar_url
           from public.company_members cm join public.profiles p on p.id = cm.profile_id
           where cm.company_id = $1 order by cm.role, p.full_name""", company_id))
    out["open_jobs"] = db.rows_to_dicts(await db.fetch(
        """select id, title, location, work_mode, employment_type, pay_min, pay_max,
                  pay_currency, created_at, is_featured
           from public.jobs
           where company_id = $1 and status = 'open' and visibility_status <> 'removed'
           order by is_featured desc, created_at desc""", company_id))
    member = await db.fetchrow(
        "select role from public.company_members where company_id = $1 and profile_id = $2",
        company_id, user["id"])
    out["my_role"] = member["role"] if member else None
    return out


@router.put("/{company_id}")
async def update_company(company_id: str, body: CompanyIn, user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id, ("owner", "recruiter"))
    await db.execute(
        """update public.companies
           set name = $2, description = $3, website = $4, industry = $5,
               size = coalesce($6, size), logo_url = coalesce($7, logo_url)
           where id = $1""",
        company_id, body.name, body.description, body.website, body.industry,
        body.size, body.logo_url,
    )
    return {"updated": True}


@router.post("/{company_id}/verification")
async def submit_verification(company_id: str, body: VerificationSubmitIn,
                              user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id, ("owner",))
    status = await db.fetchval("select verification_status from public.companies where id = $1", company_id)
    if status == "verified":
        raise HTTPException(400, "Company is already verified")
    await db.execute(
        """update public.companies
           set verification_status = 'pending', verification_note = $2,
               verification_documents = $3, verification_submitted_at = now()
           where id = $1""",
        company_id, body.note, body.documents,
    )
    return {"status": "pending"}


@router.post("/{company_id}/members")
async def add_member(company_id: str, body: MemberIn, user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id, ("owner", "recruiter"))
    target = await db.fetchrow(
        "select id, role from public.profiles where lower(email) = lower($1)", body.email
    )
    if target is None:
        raise HTTPException(404, "No Recruit account with that email")
    if target["role"] != "employer":
        raise HTTPException(400, "Only employer accounts can join a company")
    await db.execute(
        """insert into public.company_members (company_id, profile_id, role)
           values ($1, $2, $3)
           on conflict (company_id, profile_id) do update set role = excluded.role""",
        company_id, target["id"], body.role,
    )
    return {"added": True}


@router.delete("/{company_id}/members/{profile_id}")
async def remove_member(company_id: str, profile_id: str, user: dict = Depends(get_current_user)):
    if str(profile_id) != str(user["id"]):
        await require_company_role(user, company_id, ("owner",))
    owners = await db.fetchval(
        "select count(*) from public.company_members where company_id = $1 and role = 'owner'",
        company_id)
    is_owner_target = await db.fetchval(
        """select 1 from public.company_members
           where company_id = $1 and profile_id = $2 and role = 'owner'""", company_id, profile_id)
    if is_owner_target and owners <= 1:
        raise HTTPException(400, "A company must keep at least one owner")
    await db.execute(
        "delete from public.company_members where company_id = $1 and profile_id = $2",
        company_id, profile_id,
    )
    return {"removed": True}


@router.post("/{company_id}/follow")
async def follow_company(company_id: str, user: dict = Depends(get_current_user)):
    exists = await db.fetchval("select 1 from public.companies where id = $1", company_id)
    if not exists:
        raise HTTPException(404, "Company not found")
    await db.execute(
        """insert into public.company_follows (profile_id, company_id)
           values ($1, $2) on conflict do nothing""",
        user["id"], company_id,
    )
    return {"following": True}


@router.delete("/{company_id}/follow")
async def unfollow_company(company_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        "delete from public.company_follows where profile_id = $1 and company_id = $2",
        user["id"], company_id,
    )
    return {"following": False}


@router.get("/{company_id}/analytics")
async def company_analytics(company_id: str, user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id)
    from ..deps import effective_tier
    company = await db.fetchrow(
        "select subscription_status, trial_ends_at from public.companies where id = $1", company_id)
    premium = (effective_tier({"subscription_status": company["subscription_status"],
                               "trial_ends_at": company["trial_ends_at"]}) == "premium"
               or user["effective_tier"] == "premium")

    jobs = db.rows_to_dicts(await db.fetch(
        """select id, title, status, view_count, applicant_count, created_at, is_featured
           from public.jobs where company_id = $1 order by created_at desc""", company_id))
    out = {
        "premium_analytics": premium,
        "jobs": jobs,
        "totals": {
            "views": sum(j["view_count"] for j in jobs),
            "applicants": sum(j["applicant_count"] for j in jobs),
            "open_jobs": sum(1 for j in jobs if j["status"] == "open"),
            "followers": await db.fetchval(
                "select count(*) from public.company_follows where company_id = $1", company_id),
        },
    }
    if premium:
        # Advanced analytics: funnel per stage + post engagement
        out["funnel"] = db.rows_to_dicts(await db.fetch(
            """select a.status, count(*) as count
               from public.applications a join public.jobs j on j.id = a.job_id
               where j.company_id = $1 group by a.status""", company_id))
        out["post_performance"] = db.rows_to_dicts(await db.fetch(
            """select id, left(content, 80) as preview, like_count, comment_count, created_at
               from public.posts where company_id = $1 order by created_at desc limit 10""",
            company_id))
    return out
