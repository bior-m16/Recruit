from fastapi import APIRouter, HTTPException

from ..config import get_settings
from ..services import emails

router = APIRouter(prefix="/api/dev", tags=["dev"])


@router.get("/outbox")
async def outbox():
    """Dev-only: the emails the app 'sent' (verification links, digests,
    notifications) so flows are testable without SMTP."""
    if not get_settings().dev_mode:
        raise HTTPException(404, "Not found")
    return emails.outbox()
