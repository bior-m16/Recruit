from .. import db
from ..ws import manager
from . import emails

# Notification types the user can toggle email delivery for (in-app delivery
# is always on). Keys match profiles.notification_prefs.
EMAILABLE_TYPES = {
    "message_received": "New messages",
    "application_status_changed": "Application status changes",
    "new_application": "New applicants",
    "interview_slots_offered": "Interview times offered to you",
    "interview_booked": "Interviews booked by candidates",
    "interview_cancelled": "Cancelled interviews",
    "connection_request": "Connection requests",
    "connection_accepted": "Accepted connections",
    "event_reminder": "Event reminders",
    "job_digest": "AI job digests",
    "saved_search_alert": "Saved search alerts",
    "moderation_decision": "Moderation decisions",
}


async def notify(profile_id, type_: str, payload: dict, email_subject: str | None = None):
    """Creates the in-app notification, pushes it over WebSocket, and sends
    an email when the user hasn't opted that category out."""
    row = await db.fetchrow(
        """insert into public.notifications (profile_id, type, payload)
           values ($1, $2, $3) returning *""",
        profile_id, type_, payload,
    )
    await manager.send_to_user(str(profile_id), {"type": "notification.new", "notification": dict(row)})

    if email_subject and type_ in EMAILABLE_TYPES:
        pref = await db.fetchrow(
            "select email, notification_prefs from public.profiles where id = $1", profile_id
        )
        if pref is not None and pref["notification_prefs"].get(type_, True):
            await emails.send(pref["email"], email_subject, _email_body(type_, payload), category=type_)
    return dict(row)


def _email_body(type_: str, payload: dict) -> str:
    """Plain-text email body. Now that emails actually deliver (Resend),
    users shouldn't receive raw payload dicts."""
    label = EMAILABLE_TYPES.get(type_, "Notification")
    lines = [f"{label} on Recruit:", ""]
    if type_ in ("job_digest", "saved_search_alert") and payload.get("jobs"):
        lines += [f"  • {j.get('title')} at {j.get('company', j.get('company_name', ''))}"
                  for j in payload["jobs"]]
    elif type_ == "event_reminder":
        mins = payload.get("minutes_until_start")
        lines.append(f"{payload.get('title')} starts in about {mins} minutes."
                     if mins else f"{payload.get('title')} is starting soon.")
        if payload.get("location_or_link"):
            where = "Join" if payload.get("event_type") == "virtual" else "Where"
            lines.append(f"{where}: {payload['location_or_link']}")
    elif payload.get("preview"):
        lines.append(f"“{payload['preview']}”")
    elif payload.get("message"):
        lines.append(payload["message"])
    elif payload.get("job_title"):
        detail = payload.get("status", "").replace("_", " ")
        lines.append(f"{payload['job_title']}" + (f" — {detail}" if detail else ""))
    elif payload.get("from_name"):
        lines.append(f"From {payload['from_name']}.")
    lines += ["", "Open Recruit to see the details.",
              "You can turn this email category off in Settings → Email notifications."]
    return "\n".join(lines)
