""""Your event starts soon" reminders.

Started from the app lifespan alongside the digest loops. Each cycle finds
events starting within the reminder lead time (default 1 hour) and sends an
``event_reminder`` notification to everyone who RSVP'd going or interested.

The notifications table doubles as the send log: a reminder is skipped when
the attendee already has one for the same event *and* start time, so the loop
is safe to run every minute, survives restarts, and re-reminds people if the
host reschedules the event after a reminder went out.
"""
import logging
from datetime import datetime, timedelta, timezone

from .. import db
from ..config import get_settings
from . import notifications

logger = logging.getLogger("recruit.event_reminders")


async def run_event_reminder_cycle(now: datetime | None = None) -> int:
    """Sends due reminders and returns how many were sent."""
    s = get_settings()
    now = now or datetime.now(timezone.utc)
    horizon = now + timedelta(seconds=s.event_reminder_lead_seconds)

    due = await db.fetch(
        """select e.id as event_id, e.title, e.start_time, e.event_type,
                  e.location_or_link, r.profile_id
           from public.events e
           join public.event_rsvps r on r.event_id = e.id
           join public.profiles p on p.id = r.profile_id
           where e.start_time > $1 and e.start_time <= $2
             and r.rsvp_status in ('going', 'interested')
             and p.account_status = 'active'
             and not exists (
               select 1 from public.notifications n
               where n.profile_id = r.profile_id
                 and n.type = 'event_reminder'
                 and n.payload->>'event_id' = e.id::text
                 and n.payload->>'start_time' = to_char(
                       e.start_time at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
             )
           order by e.start_time""",
        now, horizon,
    )

    sent = 0
    for row in due:
        minutes = max(1, round((row["start_time"] - now).total_seconds() / 60))
        payload = {
            "event_id": str(row["event_id"]),
            "title": row["title"],
            "start_time": row["start_time"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event_type": row["event_type"],
            "location_or_link": row["location_or_link"],
            "minutes_until_start": minutes,
        }
        try:
            await notifications.notify(
                row["profile_id"], "event_reminder", payload,
                email_subject=f"Starting soon: {row['title']}",
            )
            sent += 1
        except Exception:
            # One bad recipient shouldn't block everyone else's reminder. If the
            # in-app row was never written, the next cycle retries it.
            logger.exception("event reminder failed for event %s profile %s",
                             row["event_id"], row["profile_id"])
    if sent:
        logger.info("sent %d event reminders", sent)
    return sent
