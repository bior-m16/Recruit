from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_company_role

router = APIRouter(prefix="/api/events", tags=["events"])


class EventIn(BaseModel):
    company_id: str | None = None
    school_id: str | None = None
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(None, max_length=8000)
    event_type: str = Field(pattern="^(virtual|in_person)$")
    start_time: datetime
    end_time: datetime | None = None
    location_or_link: str | None = Field(None, max_length=500)


EVENT_SELECT = """
    select e.*, c.name as company_name, c.logo_url as company_logo,
           s.name as school_name, s.logo_url as school_logo,
           (select count(*) from public.event_rsvps r
            where r.event_id = e.id and r.rsvp_status = 'going') as going_count,
           (select count(*) from public.event_rsvps r
            where r.event_id = e.id and r.rsvp_status = 'interested') as interested_count
    from public.events e
    left join public.companies c on c.id = e.company_id
    left join public.schools s on s.id = e.school_id
"""


@router.get("")
async def list_events(upcoming: bool = True, month: str = "", user: dict = Depends(get_current_user)):
    """List events; `month=YYYY-MM` powers the calendar view."""
    conditions, args = ["true"], []
    if month:
        try:
            start = datetime.strptime(month, "%Y-%m")
        except ValueError:
            raise HTTPException(400, "month must be YYYY-MM")
        args.append(start)
        conditions.append(f"e.start_time >= ${len(args)} and e.start_time < ${len(args)} + interval '1 month'")
    elif upcoming:
        conditions.append("e.start_time > now() - interval '6 hours'")
    rows = await db.fetch(
        f"""{EVENT_SELECT} where {' and '.join(conditions)}
            order by e.start_time limit 100""",
        *args,
    )
    events = db.rows_to_dicts(rows)
    my_rsvps = {str(r["event_id"]): r["rsvp_status"] for r in await db.fetch(
        "select event_id, rsvp_status from public.event_rsvps where profile_id = $1", user["id"])}
    for e in events:
        e["my_rsvp"] = my_rsvps.get(str(e["id"]))
    return events


@router.get("/{event_id}")
async def get_event(event_id: str, user: dict = Depends(get_current_user)):
    rows = await db.fetch(f"{EVENT_SELECT} where e.id = $1", event_id)
    if not rows:
        raise HTTPException(404, "Event not found")
    event = dict(rows[0])
    event["my_rsvp"] = await db.fetchval(
        "select rsvp_status from public.event_rsvps where event_id = $1 and profile_id = $2",
        event_id, user["id"])
    event["attendees"] = db.rows_to_dicts(await db.fetch(
        """select p.id, p.full_name, p.headline, p.avatar_url, p.role, r.rsvp_status
           from public.event_rsvps r join public.profiles p on p.id = r.profile_id
           where r.event_id = $1 and r.rsvp_status in ('going', 'interested')
           order by r.rsvp_status, p.full_name limit 100""", event_id))
    # "Attending employers": companies whose members RSVP'd going (career fairs).
    event["attending_companies"] = db.rows_to_dicts(await db.fetch(
        """select distinct c.id, c.name, c.logo_url, c.verification_status
           from public.event_rsvps r
           join public.company_members cm on cm.profile_id = r.profile_id
           join public.companies c on c.id = cm.company_id
           where r.event_id = $1 and r.rsvp_status = 'going'""", event_id))
    return event


@router.post("")
async def create_event(body: EventIn, user: dict = Depends(get_current_user)):
    if bool(body.company_id) == bool(body.school_id):
        raise HTTPException(400, "Provide exactly one of company_id or school_id")
    if body.company_id:
        await require_company_role(user, body.company_id, ("owner", "recruiter"))
    else:
        if user["role"] != "platform_admin":
            is_admin = await db.fetchval(
                "select 1 from public.school_admins where school_id = $1 and profile_id = $2",
                body.school_id, user["id"])
            if not is_admin:
                raise HTTPException(403, "Not an admin of this school")
    if body.end_time is not None and body.end_time < body.start_time:
        raise HTTPException(400, "end_time is before start_time")
    row = await db.fetchrow(
        """insert into public.events
             (company_id, school_id, title, description, event_type, start_time, end_time,
              location_or_link, created_by)
           values ($1, $2, $3, $4, $5, $6, $7, $8, $9) returning *""",
        body.company_id, body.school_id, body.title, body.description, body.event_type,
        body.start_time, body.end_time, body.location_or_link, user["id"],
    )
    return dict(row)


@router.post("/{event_id}/rsvp")
async def rsvp(event_id: str, status: str, user: dict = Depends(get_current_user)):
    if status not in ("going", "interested", "not_going"):
        raise HTTPException(400, "status must be going, interested or not_going")
    exists = await db.fetchval("select 1 from public.events where id = $1", event_id)
    if not exists:
        raise HTTPException(404, "Event not found")
    await db.execute(
        """insert into public.event_rsvps (event_id, profile_id, rsvp_status)
           values ($1, $2, $3)
           on conflict (event_id, profile_id) do update set rsvp_status = excluded.rsvp_status""",
        event_id, user["id"], status,
    )
    return {"rsvp": status}
