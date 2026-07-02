from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user
from ..rate_limit import rate_limit

router = APIRouter(prefix="/api/reports", tags=["trust-safety"])

TARGET_TYPES = ("post", "job", "message", "profile", "comment")
TARGET_TABLES = {
    "post": "public.posts", "job": "public.jobs", "message": "public.messages",
    "profile": "public.profiles", "comment": "public.post_comments",
}


class ReportIn(BaseModel):
    target_type: str
    target_id: str
    reason: str = Field(min_length=3, max_length=120)
    details: str | None = Field(None, max_length=2000)


@router.post("", dependencies=[Depends(rate_limit("reports", 20, 3600))])
async def create_report(body: ReportIn, user: dict = Depends(get_current_user)):
    if body.target_type not in TARGET_TYPES:
        raise HTTPException(400, f"target_type must be one of {TARGET_TYPES}")
    exists = await db.fetchval(
        f"select 1 from {TARGET_TABLES[body.target_type]} where id = $1", body.target_id
    )
    if not exists:
        raise HTTPException(404, "Reported content not found")
    dup = await db.fetchval(
        """select 1 from public.reports
           where reporter_id = $1 and target_type = $2 and target_id = $3
             and status in ('open', 'under_review')""",
        user["id"], body.target_type, body.target_id,
    )
    if dup:
        raise HTTPException(409, "You already reported this")
    # The reports_auto_limit_content trigger handles threshold-based
    # limited_reach; nothing else to do here.
    row = await db.fetchrow(
        """insert into public.reports (reporter_id, target_type, target_id, reason, details)
           values ($1, $2, $3, $4, $5) returning id, status, created_at""",
        user["id"], body.target_type, body.target_id, body.reason, body.details,
    )
    return dict(row)


@router.get("/mine")
async def my_reports(user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        """select id, target_type, target_id, reason, status, created_at, resolved_at
           from public.reports where reporter_id = $1 order by created_at desc limit 50""",
        user["id"],
    )
    return db.rows_to_dicts(rows)
