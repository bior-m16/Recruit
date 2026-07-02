from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import db
from ..deps import get_current_user
from ..services import notifications

router = APIRouter(prefix="/api/connections", tags=["connections"])


class ConnectIn(BaseModel):
    addressee_id: str


@router.get("")
async def my_connections(user: dict = Depends(get_current_user)):
    accepted = db.rows_to_dicts(await db.fetch(
        """select cn.id, cn.created_at,
                  p.id as profile_id, p.full_name, p.headline, p.avatar_url, p.role
           from public.connections cn
           join public.profiles p
             on p.id = case when cn.requester_id = $1 then cn.addressee_id else cn.requester_id end
           where cn.status = 'accepted' and (cn.requester_id = $1 or cn.addressee_id = $1)
           order by p.full_name""", user["id"]))
    incoming = db.rows_to_dicts(await db.fetch(
        """select cn.id, cn.created_at, p.id as profile_id, p.full_name, p.headline, p.avatar_url, p.role
           from public.connections cn join public.profiles p on p.id = cn.requester_id
           where cn.addressee_id = $1 and cn.status = 'pending'
           order by cn.created_at desc""", user["id"]))
    outgoing = db.rows_to_dicts(await db.fetch(
        """select cn.id, cn.created_at, p.id as profile_id, p.full_name, p.headline, p.avatar_url, p.role
           from public.connections cn join public.profiles p on p.id = cn.addressee_id
           where cn.requester_id = $1 and cn.status = 'pending'
           order by cn.created_at desc""", user["id"]))
    return {"accepted": accepted, "incoming": incoming, "outgoing": outgoing}


@router.get("/suggestions")
async def suggestions(user: dict = Depends(get_current_user)):
    """People you may know: shared school affiliation or mutual connections."""
    rows = await db.fetch(
        """with my_schools as (
             select school_id from public.candidate_school_affiliations where candidate_id = $1
           ),
           my_conns as (
             select case when requester_id = $1 then addressee_id else requester_id end as pid
             from public.connections where status = 'accepted' and (requester_id = $1 or addressee_id = $1)
           )
           select p.id as profile_id, p.full_name, p.headline, p.avatar_url, p.role,
                  (select count(*) from public.connections c2
                   where c2.status = 'accepted'
                     and ((c2.requester_id = p.id and c2.addressee_id in (select pid from my_conns))
                       or (c2.addressee_id = p.id and c2.requester_id in (select pid from my_conns)))
                  ) as mutual_count,
                  exists (select 1 from public.candidate_school_affiliations csa
                          where csa.candidate_id = p.id and csa.school_id in (select school_id from my_schools)
                  ) as same_school
           from public.profiles p
           where p.id <> $1 and p.account_status = 'active'
             and p.role in ('candidate', 'employer')
             and p.id not in (select pid from my_conns)
             and not exists (select 1 from public.connections c3
                             where c3.status = 'pending'
                               and ((c3.requester_id = $1 and c3.addressee_id = p.id)
                                 or (c3.addressee_id = $1 and c3.requester_id = p.id)))
             and not public.is_blocked_between($1, p.id)
           order by same_school desc, mutual_count desc, p.created_at desc
           limit 10""",
        user["id"],
    )
    return [r for r in db.rows_to_dicts(rows) if r["mutual_count"] > 0 or r["same_school"]] or db.rows_to_dicts(rows)[:5]


@router.post("")
async def request_connection(body: ConnectIn, user: dict = Depends(get_current_user)):
    if str(body.addressee_id) == str(user["id"]):
        raise HTTPException(400, "You can't connect with yourself")
    blocked = await db.fetchval(
        "select public.is_blocked_between($1, $2)", user["id"], body.addressee_id)
    if blocked:
        raise HTTPException(403, "Unable to send connection request")
    target = await db.fetchval(
        "select 1 from public.profiles where id = $1 and account_status = 'active'", body.addressee_id)
    if not target:
        raise HTTPException(404, "Profile not found")
    existing = await db.fetchrow(
        """select id, status, requester_id from public.connections
           where (requester_id = $1 and addressee_id = $2) or (requester_id = $2 and addressee_id = $1)""",
        user["id"], body.addressee_id,
    )
    if existing:
        if existing["status"] == "accepted":
            raise HTTPException(409, "Already connected")
        if existing["status"] == "pending":
            raise HTTPException(409, "A request is already pending")
        # Declined earlier: allow a fresh request by replacing the old row.
        await db.execute("delete from public.connections where id = $1", existing["id"])
    row = await db.fetchrow(
        """insert into public.connections (requester_id, addressee_id) values ($1, $2) returning id""",
        user["id"], body.addressee_id,
    )
    await notifications.notify(
        body.addressee_id, "connection_request",
        {"connection_id": str(row["id"]), "from_name": user["full_name"], "from_id": str(user["id"])},
        email_subject=f"{user['full_name']} wants to connect on Recruit",
    )
    return {"id": str(row["id"]), "status": "pending"}


@router.post("/{connection_id}/respond")
async def respond(connection_id: str, accept: bool, user: dict = Depends(get_current_user)):
    row = await db.fetchrow(
        """update public.connections set status = $3, responded_at = now()
           where id = $1 and addressee_id = $2 and status = 'pending'
           returning requester_id""",
        connection_id, user["id"], "accepted" if accept else "declined",
    )
    if row is None:
        raise HTTPException(404, "Request not found")
    if accept:
        await notifications.notify(
            row["requester_id"], "connection_accepted",
            {"by_name": user["full_name"], "by_id": str(user["id"])},
            email_subject=f"{user['full_name']} accepted your connection request",
        )
    return {"status": "accepted" if accept else "declined"}


@router.delete("/{connection_id}")
async def remove_connection(connection_id: str, user: dict = Depends(get_current_user)):
    res = await db.execute(
        "delete from public.connections where id = $1 and (requester_id = $2 or addressee_id = $2)",
        connection_id, user["id"],
    )
    if res == "DELETE 0":
        raise HTTPException(404, "Connection not found")
    return {"deleted": True}


# --- blocking -----------------------------------------------------------------

@router.post("/block/{profile_id}")
async def block_user(profile_id: str, user: dict = Depends(get_current_user)):
    if str(profile_id) == str(user["id"]):
        raise HTTPException(400, "You can't block yourself")
    await db.execute(
        "insert into public.blocks (blocker_id, blocked_id) values ($1, $2) on conflict do nothing",
        user["id"], profile_id,
    )
    # Blocking also severs any connection between the two.
    await db.execute(
        """delete from public.connections
           where (requester_id = $1 and addressee_id = $2) or (requester_id = $2 and addressee_id = $1)""",
        user["id"], profile_id,
    )
    return {"blocked": True}


@router.delete("/block/{profile_id}")
async def unblock_user(profile_id: str, user: dict = Depends(get_current_user)):
    await db.execute(
        "delete from public.blocks where blocker_id = $1 and blocked_id = $2",
        user["id"], profile_id,
    )
    return {"blocked": False}


@router.get("/blocked")
async def blocked_users(user: dict = Depends(get_current_user)):
    rows = await db.fetch(
        """select b.blocked_id as profile_id, b.created_at, p.full_name, p.avatar_url
           from public.blocks b join public.profiles p on p.id = b.blocked_id
           where b.blocker_id = $1 order by b.created_at desc""",
        user["id"],
    )
    return db.rows_to_dicts(rows)
