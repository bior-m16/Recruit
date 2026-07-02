import logging
from datetime import datetime, timezone

logger = logging.getLogger("recruit.email")

# Dev outbox: last N "sent" emails, exposed at /api/dev/outbox so email
# verification and notification emails are testable without an SMTP server.
# Swap send() for an SES/Resend/Postmark call in production -- callers only
# ever use send().
_outbox: list[dict] = []
_MAX_OUTBOX = 200


def send(to: str, subject: str, body: str, category: str = "general"):
    entry = {
        "to": to,
        "subject": subject,
        "body": body,
        "category": category,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    _outbox.append(entry)
    del _outbox[:-_MAX_OUTBOX]
    logger.info("EMAIL to=%s subject=%r", to, subject)


def outbox(limit: int = 50) -> list[dict]:
    return list(reversed(_outbox[-limit:]))
