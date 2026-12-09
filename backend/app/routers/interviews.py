"""Interview scheduling.

When an application is in the "interviewing" stage the hiring team offers
time slots and the candidate books one. Employers can withdraw a slot
(cancelling a booking notifies the candidate); candidates can release their
booking and pick another open slot.
"""
from datetime import datetime, timedelta, timezone

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_candidate, require_company_role
from ..services import notifications

router = APIRouter(tags=["interviews"])

MAX_OPEN_SLOTS = 20
MAX_DAYS_AHEAD = 180


class SlotIn(BaseModel):
    starts_at: datetime
    duration_minutes: int = Field(30, ge=10, le=480)


class OfferSlotsIn(BaseModel):
    slots: list[SlotIn] = Field(min_length=1, max_length=10)
    location: str | None = Field(None, max_length=500)


async def _load_application(application_id: str):
    row = await db.fetchrow(
        """select a.id, a.status, a.candidate_id, j.company_id, j.title as job_title,
                  c.name as company_name
           from public.applications a
           join public.jobs j on j.id = a.job_id
           join public.companies c on c.id = j.company_id
           where a.id = $1""",
        application_id,
    )
    if row is None:
        raise HTTPException(404, "Application not found")
    return row


async def _load_slot(slot_id: str):
    row = await db.fetchrow(
        """select s.*, a.status as application_status, a.candidate_id, j.company_id,
                  j.title as job_title, c.name as company_name
           from public.interview_slots s
           join public.applications a on a.id = s.application_id
           join public.jobs j on j.id = a.job_id
           join public.companies c on c.id = j.company_id
           where s.id = $1""",
        slot_id,
    )
    if row is None:
        raise HTTPException(404, "Interview slot not found")
    return row


async def _hiring_team(company_id):
    return await db.fetch(
        """select profile_id from public.company_members
           where company_id = $1 and role in ('owner', 'recruiter')""",
        company_id,
    )


def _when(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%a %b %d, %Y at %H:%M UTC")


async def _slots_for(application_id: str, include_cancelled: bool):
    status_filter = "" if include_cancelled else "and status <> 'cancelled'"
    rows = await db.fetch(
        f"""select id, application_id, starts_at, duration_minutes, location, status,
                   booked_at, created_at
            from public.interview_slots
            where application_id = $1 {status_filter}
            order by starts_at""",
        application_id,
    )
    return db.rows_to_dicts(rows)


@router.get("/api/applications/{application_id}/interview-slots")
async def list_slots(application_id: str, user: dict = Depends(get_current_user)):
    app = await _load_application(application_id)
    is_candidate = str(app["candidate_id"]) == str(user["id"])
    if not is_candidate:
        await require_company_role(user, app["company_id"])
    slots = await _slots_for(application_id, include_cancelled=False)
    now = datetime.now(timezone.utc)
    if is_candidate:
        # Candidates only see what they can act on: their booking, plus
        # future open slots while the application is still interviewing.
        slots = [s for s in slots if s["status"] == "booked"
                 or (app["status"] == "interviewing" and s["starts_at"] > now)]
    booked = next((s for s in slots if s["status"] == "booked"), None)
    return {"application_status": app["status"], "booked": booked, "slots": slots}


@router.post("/api/applications/{application_id}/interview-slots")
async def offer_slots(application_id: str, body: OfferSlotsIn, user: dict = Depends(get_current_user)):
    app = await _load_application(application_id)
    await require_company_role(user, app["company_id"])
    if app["status"] != "interviewing":
        raise HTTPException(409, "Move the candidate to Interviewing before offering times")

    now = datetime.now(timezone.utc)
    starts = []
    for s in body.slots:
        ts = s.starts_at if s.starts_at.tzinfo else s.starts_at.replace(tzinfo=timezone.utc)
        if ts <= now:
            raise HTTPException(400, "Interview times must be in the future")
        if ts > now + timedelta(days=MAX_DAYS_AHEAD):
            raise HTTPException(400, f"Interview times must be within {MAX_DAYS_AHEAD} days")
        starts.append((ts, s.duration_minutes))
    if len({ts for ts, _ in starts}) != len(starts):
        raise HTTPException(400, "Two of the offered times are the same")

    existing = await db.fetch(
        """select starts_at from public.interview_slots
           where application_id = $1 and status <> 'cancelled'""",
        application_id,
    )
    taken = {r["starts_at"] for r in existing}
    if any(ts in taken for ts, _ in starts):
        raise HTTPException(409, "One of these times is already on offer")
    if len(existing) + len(starts) > MAX_OPEN_SLOTS:
        raise HTTPException(400, f"At most {MAX_OPEN_SLOTS} times can be on offer per candidate")

    location = (body.location or "").strip() or None
    created = []
    for ts, minutes in starts:
        row = await db.fetchrow(
            """insert into public.interview_slots
                 (application_id, starts_at, duration_minutes, location, created_by)
               values ($1, $2, $3, $4, $5)
               returning id, application_id, starts_at, duration_minutes, location, status,
                         booked_at, created_at""",
            application_id, ts, minutes, location, user["id"],
        )
        created.append(dict(row))

    n = len(created)
    await notifications.notify(
        app["candidate_id"], "interview_slots_offered",
        {"application_id": str(application_id), "job_title": app["job_title"],
         "company_name": app["company_name"], "slot_count": n,
         "message": f"{app['company_name']} offered {n} interview time{'s' if n != 1 else ''} "
                    f"for {app['job_title']}. Pick the one that suits you."},
        email_subject=f"Pick an interview time for {app['job_title']}",
    )
    return {"slots": created}


@router.post("/api/interview-slots/{slot_id}/book")
async def book_slot(slot_id: str, user: dict = Depends(require_candidate)):
    slot = await _load_slot(slot_id)
    if str(slot["candidate_id"]) != str(user["id"]):
        raise HTTPException(404, "Interview slot not found")
    if slot["application_status"] != "interviewing":
        raise HTTPException(409, "This application is no longer in the interview stage")
    if slot["status"] == "booked":
        return {"slot": dict(slot)}
    if slot["status"] != "open":
        raise HTTPException(409, "This time is no longer available")
    if slot["starts_at"] <= datetime.now(timezone.utc):
        raise HTTPException(409, "This time has already passed")

    try:
        row = await db.fetchrow(
            """update public.interview_slots set status = 'booked', booked_at = now()
               where id = $1 and status = 'open'
               returning id, application_id, starts_at, duration_minutes, location, status,
                         booked_at, created_at""",
            slot_id,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(409, "You already booked an interview for this application. "
                                 "Release it first to pick another time.")
    if row is None:
        raise HTTPException(409, "This time is no longer available")

    when = _when(row["starts_at"])
    for r in await _hiring_team(slot["company_id"]):
        await notifications.notify(
            r["profile_id"], "interview_booked",
            {"application_id": str(slot["application_id"]), "job_title": slot["job_title"],
             "candidate_name": user["full_name"], "starts_at": row["starts_at"].isoformat(),
             "message": f"{user['full_name']} booked an interview for {slot['job_title']} on {when}."},
            email_subject=f"Interview booked: {user['full_name']} for {slot['job_title']}",
        )
    return {"slot": dict(row)}


@router.post("/api/interview-slots/{slot_id}/release")
async def release_slot(slot_id: str, user: dict = Depends(require_candidate)):
    """Candidate gives up their booking so they can pick a different time."""
    slot = await _load_slot(slot_id)
    if str(slot["candidate_id"]) != str(user["id"]):
        raise HTTPException(404, "Interview slot not found")
    if slot["status"] != "booked":
        raise HTTPException(409, "This time isn't booked")
    if slot["starts_at"] <= datetime.now(timezone.utc):
        raise HTTPException(409, "This interview has already started")
    await db.execute(
        "update public.interview_slots set status = 'open', booked_at = null where id = $1", slot_id)

    when = _when(slot["starts_at"])
    for r in await _hiring_team(slot["company_id"]):
        await notifications.notify(
            r["profile_id"], "interview_cancelled",
            {"application_id": str(slot["application_id"]), "job_title": slot["job_title"],
             "by": "candidate", "candidate_name": user["full_name"],
             "message": f"{user['full_name']} cancelled their {when} interview for "
                        f"{slot['job_title']}. The time is open again."},
            email_subject=f"Interview cancelled: {user['full_name']} for {slot['job_title']}",
        )
    return {"status": "open"}


@router.delete("/api/interview-slots/{slot_id}")
async def cancel_slot(slot_id: str, user: dict = Depends(get_current_user)):
    """Hiring team withdraws a time. If the candidate had booked it, they're told."""
    slot = await _load_slot(slot_id)
    await require_company_role(user, slot["company_id"])
    if slot["status"] == "cancelled":
        return {"status": "cancelled"}
    await db.execute(
        "update public.interview_slots set status = 'cancelled' where id = $1", slot_id)
    if slot["status"] == "booked":
        when = _when(slot["starts_at"])
        await notifications.notify(
            slot["candidate_id"], "interview_cancelled",
            {"application_id": str(slot["application_id"]), "job_title": slot["job_title"],
             "by": "employer", "company_name": slot["company_name"],
             "message": f"{slot['company_name']} cancelled your {when} interview for "
                        f"{slot['job_title']}. Check Recruit for other times."},
            email_subject=f"Interview cancelled for {slot['job_title']}",
        )
    return {"status": "cancelled"}
