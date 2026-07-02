from .. import db
from ..ws import manager
from . import emails

# Notification types the user can toggle email delivery for (in-app delivery
# is always on). Keys match profiles.notification_prefs.
EMAILABLE_TYPES = {
    "message_received": "New messages",
    "application_status_changed": "Application status changes",
    "new_application": "New applicants",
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
            emails.send(pref["email"], email_subject, str(payload), category=type_)
    return dict(row)
