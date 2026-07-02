from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from .. import db
from ..deps import get_current_user, require_company_role
from ..rate_limit import rate_limit
from ..services.storage import storage

router = APIRouter(tags=["files"])


@router.post("/api/uploads/resume", dependencies=[Depends(rate_limit("uploads", 30, 3600))])
async def upload_resume(file: UploadFile, user: dict = Depends(get_current_user)):
    key = await storage.save("resumes", str(user["id"]), file)
    await db.execute(
        "insert into public.candidate_profiles (id) values ($1) on conflict do nothing", user["id"])
    await db.execute(
        "update public.candidate_profiles set resume_url = $2 where id = $1", user["id"], key)
    return {"key": key}


@router.post("/api/uploads/avatar", dependencies=[Depends(rate_limit("uploads", 30, 3600))])
async def upload_avatar(file: UploadFile, user: dict = Depends(get_current_user)):
    key = await storage.save("avatars", str(user["id"]), file)
    await db.execute("update public.profiles set avatar_url = $2 where id = $1", user["id"], key)
    return {"key": key}


@router.post("/api/uploads/company-logo/{company_id}",
             dependencies=[Depends(rate_limit("uploads", 30, 3600))])
async def upload_logo(company_id: str, file: UploadFile, user: dict = Depends(get_current_user)):
    await require_company_role(user, company_id, ("owner", "recruiter"))
    key = await storage.save("company-logos", company_id, file)
    await db.execute("update public.companies set logo_url = $2 where id = $1", company_id, key)
    return {"key": key}


@router.get("/api/files/{key:path}")
async def get_file(key: str, request: Request):
    """Serves stored files with the same access rules as the Supabase Storage
    policies: public buckets are open (so <img> tags work without headers);
    resumes are owner / employer-with-matching-application / admin only."""
    if not storage.is_public(key):
        user = await get_current_user(request)
        bucket = storage.bucket_of(key)
        if bucket != "resumes":
            raise HTTPException(404, "File not found")
        owner_id = key.split("/")[1] if key.count("/") >= 2 else ""
        allowed = str(user["id"]) == owner_id or user["role"] == "platform_admin"
        if not allowed:
            allowed = bool(await db.fetchval(
                """select 1 from public.applications a
                   join public.jobs j on j.id = a.job_id
                   join public.company_members cm on cm.company_id = j.company_id
                   where a.resume_url_snapshot = $1 and cm.profile_id = $2""",
                key, user["id"],
            ))
        if not allowed:
            raise HTTPException(403, "You don't have access to this file")
    return FileResponse(storage.open_path(key))
