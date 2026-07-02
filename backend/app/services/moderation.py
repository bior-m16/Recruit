import re

from .. import db

SYSTEM_ADMIN_EMAIL = "system@recruit.app"

# Cheap heuristics for obviously suspicious content. Anything tripping these
# gets limited reach + queued for human review -- never auto-removed.
_URL_SHORTENERS = re.compile(r"\b(bit\.ly|tinyurl\.com|t\.co|goo\.gl|rb\.gy|shorturl\.at)/", re.I)
_MANY_LINKS = re.compile(r"(https?://\S+.*?){4,}", re.S)


async def _spam_keywords() -> list[str]:
    row = await db.fetchrow(
        "select value from public.app_settings where key = 'moderation.spam_keywords'"
    )
    return row["value"] if row else []


async def check_content(text: str) -> str | None:
    """Returns a reason string if the text trips an automated check."""
    lowered = (text or "").lower()
    for kw in await _spam_keywords():
        if kw.lower() in lowered:
            return f"spam keyword match: {kw!r}"
    if _URL_SHORTENERS.search(lowered):
        return "suspicious shortened link"
    if _MANY_LINKS.search(lowered):
        return "excessive links"
    return None


async def _system_admin_id():
    return await db.fetchval(
        "select id from public.profiles where email = $1", SYSTEM_ADMIN_EMAIL
    ) or await db.fetchval(
        "select id from public.profiles where role = 'platform_admin' order by created_at limit 1"
    )


async def auto_limit(target_type: str, target_id, reason: str):
    """Limit reach immediately and log it, attributed to the system actor.
    The poster is intentionally NOT notified until a human decides."""
    table = "posts" if target_type == "post" else "jobs"
    await db.execute(
        f"update public.{table} set visibility_status = 'limited_reach' "
        "where id = $1 and visibility_status = 'normal'",
        target_id,
    )
    admin_id = await _system_admin_id()
    if admin_id:
        await db.execute(
            """insert into public.moderation_actions (target_type, target_id, action, admin_id, notes)
               values ($1, $2, 'limited_reach', $3, $4)""",
            target_type, target_id, admin_id, f"auto: {reason}",
        )


async def check_duplicate_mass_posting(author_id, content: str) -> bool:
    """Duplicate mass-posting check: same author, same content, last hour."""
    count = await db.fetchval(
        """select count(*) from public.posts
           where author_profile_id = $1 and content = $2
             and created_at > now() - interval '1 hour'""",
        author_id, content,
    )
    return (count or 0) >= 2
