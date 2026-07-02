from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user
from ..services import feature_gate
from ..services.cache import get_cache

router = APIRouter(prefix="/api/search", tags=["search"])


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    query: str = Field("", max_length=300)
    filters: dict = {}
    alerts_enabled: bool = True


@router.get("")
async def global_search(q: str, user: dict = Depends(get_current_user)):
    """Global search across people, companies, jobs, schools. FTS with
    trigram fallback for fuzzy names; results cached briefly."""
    q = q.strip()[:120]
    if not q:
        return {"people": [], "companies": [], "jobs": [], "schools": []}

    cache = await get_cache()
    cache_key = f"search:global:{q.lower()}:{user['id']}"
    cached = await cache.get(cache_key)
    if cached is not None:
        return cached

    like = f"%{q}%"
    people = db.rows_to_dicts(await db.fetch(
        """select p.id, p.full_name, p.headline, p.avatar_url, p.role, p.location
           from public.profiles p
           where p.account_status = 'active' and p.id <> $2
             and not public.is_blocked_between($2, p.id)
             and (p.search_vector @@ plainto_tsquery('english', $1)
                  or p.full_name % $1 or p.full_name ilike $3)
           order by similarity(p.full_name, $1) desc, p.full_name
           limit 8""", q, user["id"], like))
    companies = db.rows_to_dicts(await db.fetch(
        """select c.id, c.name, c.logo_url, c.industry, c.verification_status
           from public.companies c
           where c.search_vector @@ plainto_tsquery('english', $1)
              or c.name % $1 or c.name ilike $2
           order by similarity(c.name, $1) desc limit 8""", q, like))
    jobs = db.rows_to_dicts(await db.fetch(
        """select j.id, j.title, j.location, j.employment_type,
                  c.name as company_name, c.logo_url, c.verification_status
           from public.jobs j join public.companies c on c.id = j.company_id
           where j.status = 'open' and j.visibility_status = 'normal' and j.visibility = 'public'
             and (j.search_vector @@ plainto_tsquery('english', $1)
                  or j.title % $1 or j.title ilike $2)
           order by ts_rank(j.search_vector, plainto_tsquery('english', $1)) desc
           limit 8""", q, like))
    schools = db.rows_to_dicts(await db.fetch(
        """select s.id, s.name, s.logo_url, s.verified from public.schools s
           where s.name % $1 or s.name ilike $2
           order by similarity(s.name, $1) desc limit 5""", q, like))

    result = {"people": people, "companies": companies, "jobs": jobs, "schools": schools}
    await cache.set(cache_key, result, ttl_seconds=30)
    return result


# --- saved searches ------------------------------------------------------------

@router.get("/saved")
async def list_saved(user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        "select * from public.saved_searches where profile_id = $1 order by created_at desc",
        user["id"],
    )
    return db.rows_to_dicts(rows)


@router.post("/saved")
async def create_saved(body: SavedSearchIn, user: dict = Depends(get_current_user)):
    await feature_gate.ensure_can_save_search(user)
    row = await db.fetchrow(
        """insert into public.saved_searches (profile_id, name, query, filters, alerts_enabled)
           values ($1, $2, $3, $4, $5) returning *""",
        user["id"], body.name, body.query, body.filters, body.alerts_enabled,
    )
    return dict(row)


@router.delete("/saved/{saved_id}")
async def delete_saved(saved_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        "delete from public.saved_searches where id = $1 and profile_id = $2",
        saved_id, user["id"],
    )
    return {"deleted": True}


@router.post("/saved/{saved_id}/alerts")
async def toggle_alerts(saved_id: str, enabled: bool, user: dict = Depends(get_current_user)):
    await db.execute(
        "update public.saved_searches set alerts_enabled = $3 where id = $1 and profile_id = $2",
        saved_id, user["id"], enabled,
    )
    return {"alerts_enabled": enabled}


# --- schools directory (public picker at signup/onboarding) --------------------

schools_router = APIRouter(prefix="/api/schools", tags=["schools"])


@schools_router.get("")
async def list_schools(q: str = ""):
    if q:
        rows = await db.fetch(
            """select id, name, logo_url, verified from public.schools
               where name % $1 or name ilike $2
               order by similarity(name, $1) desc limit 20""",
            q, f"%{q}%",
        )
    else:
        rows = await db.fetch(
            "select id, name, logo_url, verified from public.schools order by name limit 50")
    return db.rows_to_dicts(rows)
