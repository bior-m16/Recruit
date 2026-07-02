from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_candidate
from ..rate_limit import rate_limit
from ..services import recommendation_service

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@router.get("")
async def recommendations(limit: int = 10, user: dict = Depends(require_candidate)):
    await db.execute(
        "insert into public.candidate_profiles (id) values ($1) on conflict do nothing", user["id"])
    jobs = await recommendation_service.get_recommendations(user["id"], limit=min(limit, 20))
    return {"jobs": jobs}


@router.post("/refresh")
async def refresh(user: dict = Depends(require_candidate)):
    count = await recommendation_service.refresh_recommendations(user["id"])
    return {"generated": count}


@router.post("/{job_id}/dismiss")
async def dismiss(job_id: str, user: dict = Depends(require_candidate)):
    res = await db.execute(
        """update public.job_recommendations set dismissed = true
           where candidate_id = $1 and job_id = $2""",
        user["id"], job_id,
    )
    if res == "UPDATE 0":
        raise HTTPException(404, "Recommendation not found")
    return {"dismissed": True}


@router.post("/assistant/chat", dependencies=[Depends(rate_limit("assistant", 60, 3600))])
async def assistant_chat(body: ChatIn, user: dict = Depends(get_current_user)):
    return await recommendation_service.answer(user, body.message)
