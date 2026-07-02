from fastapi import APIRouter, Depends

from .. import db
from ..deps import get_current_user
from ..services.notifications import EMAILABLE_TYPES

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
async def list_notifications(limit: int = 30, offset: int = 0,
                             user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        f"""select * from public.notifications where profile_id = $1
            order by created_at desc limit {min(limit, 100)} offset {max(offset, 0)}""",
        user["id"],
    )
    unread = await db.fetchval(
        "select count(*) from public.notifications where profile_id = $1 and read_at is null",
        user["id"],
    )
    return {"notifications": db.rows_to_dicts(rows), "unread_count": unread}


@router.post("/{notification_id}/read")
async def mark_read(notification_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        """update public.notifications set read_at = now()
           where id = $1 and profile_id = $2 and read_at is null""",
        notification_id, user["id"],
    )
    return {"read": True}


@router.post("/read-all")
async def mark_all_read(user: dict = Depends(get_current_user)):
    await db.execute(
        "update public.notifications set read_at = now() where profile_id = $1 and read_at is null",
        user["id"],
    )
    return {"read": True}


@router.get("/email-preferences")
async def email_preferences(user: dict = Depends(get_current_user)):
    prefs = user.get("notification_prefs") or {}
    return {
        "categories": [
            {"key": k, "label": label, "enabled": prefs.get(k, True)}
            for k, label in EMAILABLE_TYPES.items()
        ]
    }
