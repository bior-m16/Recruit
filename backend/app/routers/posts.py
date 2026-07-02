from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user, require_company_role
from ..services import moderation, notifications

router = APIRouter(prefix="/api/posts", tags=["posts"])


class PostIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    media_urls: list[str] = []
    visibility: str = Field("public", pattern="^(public|connections|private)$")
    company_id: str | None = None  # post as company page


class CommentIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


POST_SELECT = """
    select p.id, p.content, p.media_urls, p.visibility, p.visibility_status,
           p.like_count, p.comment_count, p.created_at,
           a.id as author_id, a.full_name as author_name, a.headline as author_headline,
           a.avatar_url as author_avatar,
           c.id as company_id, c.name as company_name, c.logo_url as company_logo,
           exists (select 1 from public.post_likes pl
                   where pl.post_id = p.id and pl.profile_id = $1) as liked_by_me
    from public.posts p
    join public.profiles a on a.id = p.author_profile_id
    left join public.companies c on c.id = p.company_id
"""


@router.get("/feed")
async def feed(limit: int = 20, offset: int = 0, user: dict = Depends(get_current_user)):
    """Home feed: own posts + connections + followed companies, with public
    posts backfilling for discovery. limited_reach content is excluded unless
    it's the viewer's own; blocked users are filtered both directions."""
    limit = min(limit, 50)
    rows = await db.fetch(
        f"""{POST_SELECT}
            where p.visibility_status <> 'removed'
              and (p.visibility_status = 'normal' or p.author_profile_id = $1)
              and not public.is_blocked_between($1, p.author_profile_id)
              and (
                p.author_profile_id = $1
                or (p.visibility in ('public', 'connections') and exists (
                     select 1 from public.connections cn
                     where cn.status = 'accepted'
                       and ((cn.requester_id = $1 and cn.addressee_id = p.author_profile_id)
                         or (cn.addressee_id = $1 and cn.requester_id = p.author_profile_id))))
                or (p.company_id is not null and p.visibility = 'public' and exists (
                     select 1 from public.company_follows cf
                     where cf.profile_id = $1 and cf.company_id = p.company_id))
                or p.visibility = 'public'
              )
            order by
              -- connections & followed companies rank above general public posts
              (p.author_profile_id = $1
               or exists (select 1 from public.connections cn
                          where cn.status = 'accepted'
                            and ((cn.requester_id = $1 and cn.addressee_id = p.author_profile_id)
                              or (cn.addressee_id = $1 and cn.requester_id = p.author_profile_id)))
               or exists (select 1 from public.company_follows cf
                          where cf.profile_id = $1 and cf.company_id = p.company_id)) desc,
              p.created_at desc
            limit {limit} offset {max(offset, 0)}""",
        user["id"],
    )
    return db.rows_to_dicts(rows)


@router.get("/by/{profile_id}")
async def posts_by(profile_id: str, user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        f"""{POST_SELECT}
            where p.author_profile_id = $2
              and p.visibility_status <> 'removed'
              and (p.visibility = 'public' or p.author_profile_id = $1
                   or (p.visibility = 'connections' and public.are_connected($1, $2)))
            order by p.created_at desc limit 50""",
        user["id"], profile_id,
    )
    return db.rows_to_dicts(rows)


@router.get("/company/{company_id}")
async def posts_by_company(company_id: str, user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        f"""{POST_SELECT}
            where p.company_id = $2 and p.visibility = 'public'
              and p.visibility_status = 'normal'
            order by p.created_at desc limit 50""",
        user["id"], company_id,
    )
    return db.rows_to_dicts(rows)


@router.post("")
async def create_post(body: PostIn, user: dict = Depends(get_current_user)):
    if body.company_id:
        await require_company_role(user, body.company_id)

    if await moderation.check_duplicate_mass_posting(user["id"], body.content):
        raise HTTPException(429, "You've posted this same content repeatedly — slow down")

    row = await db.fetchrow(
        """insert into public.posts (author_profile_id, company_id, content, media_urls, visibility)
           values ($1, $2, $3, $4, $5) returning *""",
        user["id"], body.company_id, body.content, body.media_urls, body.visibility,
    )
    reason = await moderation.check_content(body.content)
    if reason:
        # Silently limited; author isn't told until a moderator decides.
        await moderation.auto_limit("post", row["id"], reason)
    return dict(row)


@router.get("/{post_id}")
async def get_post(post_id: str, user: dict = Depends(get_current_user)):
    rows = await db.fetch(f"{POST_SELECT} where p.id = $2", user["id"], post_id)
    if not rows:
        raise HTTPException(404, "Post not found")
    post = dict(rows[0])
    if post["visibility_status"] == "removed" and str(post["author_id"]) != str(user["id"]):
        raise HTTPException(404, "Post not found")
    post["comments"] = db.rows_to_dicts(await db.fetch(
        """select pc.id, pc.content, pc.created_at,
                  p.id as author_id, p.full_name as author_name, p.avatar_url as author_avatar
           from public.post_comments pc join public.profiles p on p.id = pc.author_profile_id
           where pc.post_id = $1 order by pc.created_at""", post_id))
    return post


@router.delete("/{post_id}")
async def delete_post(post_id: str, user: dict = Depends(get_current_user)):
    res = await db.execute(
        "delete from public.posts where id = $1 and (author_profile_id = $2 or $3)",
        post_id, user["id"], user["role"] == "platform_admin",
    )
    if res == "DELETE 0":
        raise HTTPException(404, "Post not found")
    return {"deleted": True}


@router.post("/{post_id}/like")
async def like(post_id: str, user: dict = Depends(get_current_user)):
    exists = await db.fetchval("select 1 from public.posts where id = $1", post_id)
    if not exists:
        raise HTTPException(404, "Post not found")
    await db.execute(
        "insert into public.post_likes (post_id, profile_id) values ($1, $2) on conflict do nothing",
        post_id, user["id"],
    )
    return {"liked": True}


@router.delete("/{post_id}/like")
async def unlike(post_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        "delete from public.post_likes where post_id = $1 and profile_id = $2",
        post_id, user["id"],
    )
    return {"liked": False}


@router.post("/{post_id}/comments")
async def comment(post_id: str, body: CommentIn, user: dict = Depends(get_current_user)):
    post = await db.fetchrow("select author_profile_id from public.posts where id = $1", post_id)
    if post is None:
        raise HTTPException(404, "Post not found")
    row = await db.fetchrow(
        """insert into public.post_comments (post_id, author_profile_id, content)
           values ($1, $2, $3) returning id, content, created_at""",
        post_id, user["id"], body.content,
    )
    if str(post["author_profile_id"]) != str(user["id"]):
        await notifications.notify(
            post["author_profile_id"], "post_comment",
            {"post_id": str(post_id), "commenter": user["full_name"]},
        )
    return dict(row)
