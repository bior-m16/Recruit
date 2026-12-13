import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.asyncio

NIMBUS = "30000000-0000-0000-0000-000000000001"
GRACE = "20000000-0000-0000-0000-000000000007"   # Nimbus recruiter (host)
GOING = "20000000-0000-0000-0000-000000000001"
INTERESTED = "20000000-0000-0000-0000-000000000002"
# david, not carla: test_account deletes carla earlier in the same session.
NOT_GOING = "20000000-0000-0000-0000-000000000004"


async def _make_event(starts_in: timedelta, rsvps: dict[str, str]) -> str:
    from app import db
    event_id = str(uuid.uuid4())
    await db.execute(
        """insert into public.events (id, company_id, title, event_type, start_time,
                                      location_or_link, created_by)
           values ($1, $2, $3, 'virtual', $4, 'https://meet.example/x', $5)""",
        event_id, NIMBUS, f"Reminder test {event_id[:8]}",
        datetime.now(timezone.utc) + starts_in, GRACE,
    )
    for profile_id, status in rsvps.items():
        await db.execute(
            "insert into public.event_rsvps (event_id, profile_id, rsvp_status) values ($1, $2, $3)",
            event_id, profile_id, status,
        )
    return event_id


async def _reminded(event_id: str) -> list[str]:
    from app import db
    rows = await db.fetch(
        """select profile_id from public.notifications
           where type = 'event_reminder' and payload->>'event_id' = $1""",
        event_id,
    )
    return sorted(str(r["profile_id"]) for r in rows)


async def test_reminds_going_and_interested_once(client):
    from app.services import emails
    from app.services.event_reminders import run_event_reminder_cycle

    event_id = await _make_event(timedelta(minutes=45),
                                 {GOING: "going", INTERESTED: "interested", NOT_GOING: "not_going"})
    await run_event_reminder_cycle()
    assert await _reminded(event_id) == sorted([GOING, INTERESTED])

    # Email went out with a readable body, not a raw payload dict.
    mail = [m for m in emails._outbox if event_id[:8] in m["subject"]]
    assert mail and "starts in about" in mail[-1]["body"]
    assert "https://meet.example/x" in mail[-1]["body"]

    # Running again (the loop wakes every minute) doesn't duplicate.
    await run_event_reminder_cycle()
    assert await _reminded(event_id) == sorted([GOING, INTERESTED])


async def test_skips_events_outside_window(client):
    from app.services.event_reminders import run_event_reminder_cycle

    later = await _make_event(timedelta(hours=3), {GOING: "going"})
    past = await _make_event(timedelta(minutes=-10), {GOING: "going"})
    await run_event_reminder_cycle()
    assert await _reminded(later) == []
    assert await _reminded(past) == []


async def test_rescheduled_event_is_reminded_again(client):
    from app import db
    from app.services.event_reminders import run_event_reminder_cycle

    event_id = await _make_event(timedelta(minutes=30), {GOING: "going"})
    await run_event_reminder_cycle()
    assert await _reminded(event_id) == [GOING]

    # Host pushes it back 20 minutes; it's still inside the window, so the
    # attendee gets a fresh reminder with the new time.
    await db.execute(
        "update public.events set start_time = start_time + interval '20 minutes' where id = $1",
        event_id,
    )
    await run_event_reminder_cycle()
    assert await _reminded(event_id) == [GOING, GOING]


async def test_suspended_accounts_are_skipped(client):
    from app import db
    from app.services.event_reminders import run_event_reminder_cycle

    event_id = await _make_event(timedelta(minutes=50), {INTERESTED: "going"})
    await db.execute("update public.profiles set account_status = 'suspended' where id = $1", INTERESTED)
    try:
        await run_event_reminder_cycle()
        assert await _reminded(event_id) == []
    finally:
        await db.execute("update public.profiles set account_status = 'active' where id = $1", INTERESTED)
