import json

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .. import db
from ..deps import get_current_user
from ..rate_limit import rate_limit
from ..security import decode_token
from ..services import notifications
from ..ws import manager

router = APIRouter(tags=["messaging"])


class StartConversationIn(BaseModel):
    recipient_id: str
    message: str = Field(min_length=1, max_length=8000)


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


async def _assert_participant(conversation_id: str, user_id) -> None:
    ok = await db.fetchval(
        """select 1 from public.conversation_participants
           where conversation_id = $1 and profile_id = $2""",
        conversation_id, user_id,
    )
    if not ok:
        raise HTTPException(404, "Conversation not found")


async def _other_participants(conversation_id: str, user_id) -> list:
    rows = await db.fetch(
        """select profile_id from public.conversation_participants
           where conversation_id = $1 and profile_id <> $2""",
        conversation_id, user_id,
    )
    return [r["profile_id"] for r in rows]


@router.get("/api/conversations")
async def list_conversations(user: dict = Depends(get_current_user)):
    """Inbox, split into 'inbox' (connected senders / conversations you've
    replied in) and 'requests' (first contact from non-connections)."""
    rows = await db.fetch(
        """select c.id, c.last_message_at, cp.last_read_at,
                  p.id as other_id, p.full_name as other_name, p.headline as other_headline,
                  p.avatar_url as other_avatar, p.role as other_role,
                  (select m.content from public.messages m
                   where m.conversation_id = c.id order by m.sent_at desc limit 1) as last_message,
                  (select m.sender_id from public.messages m
                   where m.conversation_id = c.id order by m.sent_at desc limit 1) as last_sender_id,
                  (select count(*) from public.messages m
                   where m.conversation_id = c.id and m.sender_id <> $1
                     and m.sent_at > coalesce(cp.last_read_at, 'epoch'::timestamptz)) as unread_count,
                  public.are_connected($1, p.id) as connected,
                  exists (select 1 from public.messages m
                          where m.conversation_id = c.id and m.sender_id = $1) as i_have_replied
           from public.conversations c
           join public.conversation_participants cp on cp.conversation_id = c.id and cp.profile_id = $1
           join public.conversation_participants cp2 on cp2.conversation_id = c.id and cp2.profile_id <> $1
           join public.profiles p on p.id = cp2.profile_id
           where not public.is_blocked_between($1, p.id)
           order by c.last_message_at desc""",
        user["id"],
    )
    inbox, requests = [], []
    for r in db.rows_to_dicts(rows):
        # Employer<->candidate recruiting outreach lands in requests until
        # the recipient replies, mirroring LinkedIn's message-request model.
        if r["connected"] or r["i_have_replied"] or str(r["last_sender_id"]) == str(user["id"]):
            inbox.append(r)
        else:
            requests.append(r)
    return {"inbox": inbox, "requests": requests}


@router.post("/api/conversations", dependencies=[Depends(rate_limit("msg_start", 30, 3600))])
async def start_conversation(body: StartConversationIn, user: dict = Depends(get_current_user)):
    if str(body.recipient_id) == str(user["id"]):
        raise HTTPException(400, "You can't message yourself")
    blocked = await db.fetchval(
        "select public.is_blocked_between($1, $2)", user["id"], body.recipient_id)
    if blocked:
        raise HTTPException(403, "Unable to message this user")
    recipient = await db.fetchval(
        "select 1 from public.profiles where id = $1 and account_status = 'active'",
        body.recipient_id)
    if not recipient:
        raise HTTPException(404, "Recipient not found")

    existing = await db.fetchval(
        """select cp1.conversation_id
           from public.conversation_participants cp1
           join public.conversation_participants cp2
             on cp2.conversation_id = cp1.conversation_id
           join public.conversations c on c.id = cp1.conversation_id
           where cp1.profile_id = $1 and cp2.profile_id = $2 and not c.is_group
           limit 1""",
        user["id"], body.recipient_id,
    )
    if existing:
        conversation_id = existing
    else:
        conversation_id = await db.fetchval(
            "insert into public.conversations default values returning id")
        await db.execute(
            """insert into public.conversation_participants (conversation_id, profile_id)
               values ($1, $2), ($1, $3)""",
            conversation_id, user["id"], body.recipient_id,
        )
    message = await _send_message(conversation_id, user, body.message)
    return {"conversation_id": str(conversation_id), "message": message}


@router.get("/api/conversations/{conversation_id}/messages")
async def get_messages(conversation_id: str, before: str | None = None, limit: int = 50,
                       user: dict = Depends(get_current_user)):
    await _assert_participant(conversation_id, user["id"])
    limit = min(limit, 100)
    args = [conversation_id]
    before_clause = ""
    if before:
        args.append(before)
        before_clause = f"and m.sent_at < (select sent_at from public.messages where id = ${len(args)})"
    rows = await db.fetch(
        f"""select m.id, m.sender_id, m.content, m.sent_at, m.read_at,
                   p.full_name as sender_name, p.avatar_url as sender_avatar
            from public.messages m join public.profiles p on p.id = m.sender_id
            where m.conversation_id = $1 {before_clause}
            order by m.sent_at desc limit {limit}""",
        *args,
    )
    return list(reversed(db.rows_to_dicts(rows)))


async def _send_message(conversation_id, sender: dict, content: str) -> dict:
    row = await db.fetchrow(
        """insert into public.messages (conversation_id, sender_id, content)
           values ($1, $2, $3) returning id, conversation_id, sender_id, content, sent_at, read_at""",
        conversation_id, sender["id"], content,
    )
    message = dict(row)
    message["sender_name"] = sender["full_name"]
    others = await _other_participants(conversation_id, sender["id"])
    await manager.send_to_users(
        [str(o) for o in others] + [str(sender["id"])],
        {"type": "message.new", "message": message},
    )
    for other in others:
        if not manager.is_online(str(other)):
            await notifications.notify(
                other, "message_received",
                {"conversation_id": str(conversation_id), "from_name": sender["full_name"],
                 "preview": content[:120]},
                email_subject=f"New message from {sender['full_name']} on Recruit",
            )
    return message


@router.post("/api/conversations/{conversation_id}/messages",
             dependencies=[Depends(rate_limit("msg_send", 120, 3600))])
async def send_message(conversation_id: str, body: MessageIn, user: dict = Depends(get_current_user)):
    await _assert_participant(conversation_id, user["id"])
    others = await _other_participants(conversation_id, user["id"])
    for other in others:
        blocked = await db.fetchval("select public.is_blocked_between($1, $2)", user["id"], other)
        if blocked:
            raise HTTPException(403, "Unable to message this user")
    return await _send_message(conversation_id, user, body.content)


@router.post("/api/conversations/{conversation_id}/read")
async def mark_read(conversation_id: str, user: dict = Depends(get_current_user)):
    await _assert_participant(conversation_id, user["id"])
    await db.execute(
        """update public.conversation_participants set last_read_at = now()
           where conversation_id = $1 and profile_id = $2""",
        conversation_id, user["id"],
    )
    await db.execute(
        """update public.messages set read_at = now()
           where conversation_id = $1 and sender_id <> $2 and read_at is null""",
        conversation_id, user["id"],
    )
    # Read receipt to the other side(s).
    await manager.send_to_users(
        [str(o) for o in await _other_participants(conversation_id, user["id"])],
        {"type": "message.read", "conversation_id": str(conversation_id),
         "reader_id": str(user["id"])},
    )
    return {"read": True}


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str = ""):
    """Single socket per client for messaging + notifications.
    Client -> server frames: {"type": "typing", "conversation_id": ...}
    Server -> client frames: message.new, message.read, typing, notification.new
    """
    user_id = decode_token(token, "access")
    if user_id is None:
        await ws.close(code=4401)
        return
    await manager.connect(user_id, ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                frame = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if frame.get("type") == "typing" and frame.get("conversation_id"):
                conv_id = frame["conversation_id"]
                is_participant = await db.fetchval(
                    """select 1 from public.conversation_participants
                       where conversation_id = $1 and profile_id = $2""",
                    conv_id, user_id,
                )
                if is_participant:
                    await manager.send_to_users(
                        [str(o) for o in await _other_participants(conv_id, user_id)],
                        {"type": "typing", "conversation_id": conv_id, "profile_id": user_id},
                    )
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(user_id, ws)
