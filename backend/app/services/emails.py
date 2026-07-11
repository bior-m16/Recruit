import logging
from datetime import datetime, timezone

import httpx

from ..config import get_settings

logger = logging.getLogger("recruit.email")

RESEND_API_URL = "https://api.resend.com/emails"

# Recent sends are always recorded here regardless of delivery backend, so a
# platform admin can retrieve verification links / debug delivery at
# /api/admin/outbox (and /api/dev/outbox in dev mode).
_outbox: list[dict] = []
_MAX_OUTBOX = 200


async def _deliver_via_resend(to: str, subject: str, body: str) -> str:
    """Returns a delivery status string; never raises (email failures must
    not break signup/notification flows)."""
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                RESEND_API_URL,
                headers={"Authorization": f"Bearer {s.resend_api_key}"},
                json={
                    "from": s.email_from,
                    "to": [to],
                    "subject": subject,
                    "text": body,
                },
            )
        if resp.status_code in (200, 201):
            return "sent"
        logger.error("Resend rejected email to %s: %s %s", to, resp.status_code, resp.text[:300])
        return f"failed: resend {resp.status_code}"
    except Exception as exc:  # network errors, timeouts
        logger.error("Resend delivery to %s errored: %s", to, exc)
        return f"failed: {type(exc).__name__}"


async def send(to: str, subject: str, body: str, category: str = "general") -> None:
    """Single email entry point for the whole app.

    With RESEND_API_KEY set, delivers via Resend; otherwise it's outbox-only
    (closed-beta workaround: an admin reads links from /api/admin/outbox).
    Either way the send is recorded in the outbox and never raises.
    """
    status = "outbox-only"
    if get_settings().resend_api_key:
        status = await _deliver_via_resend(to, subject, body)

    _outbox.append({
        "to": to,
        "subject": subject,
        "body": body,
        "category": category,
        "status": status,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    })
    del _outbox[:-_MAX_OUTBOX]
    logger.info("EMAIL to=%s subject=%r status=%s", to, subject, status)


def outbox(limit: int = 50) -> list[dict]:
    return list(reversed(_outbox[-limit:]))
