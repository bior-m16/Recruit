import io
import json
import uuid
import zipfile

import pytest

from .conftest import SEED_PASSWORD, login

pytestmark = pytest.mark.asyncio



@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """These tests log in a lot; keep them from eating the shared login
    budget that later test modules depend on."""
    from app.rate_limit import _limiter
    _limiter._hits.clear()
    yield
    _limiter._hits.clear()


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def signup_verified(client, role="candidate", password="SuperSecret1!") -> tuple[str, dict]:
    email = f"acct-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/auth/signup", json={
        "email": email, "password": password, "full_name": f"Acct {role}", "role": role,
    })
    assert r.status_code == 200, r.text
    r = await client.post("/api/auth/verify-email", json={"token": r.json()["dev_verification_token"]})
    assert r.status_code == 200
    return email, await login(client, email, password)


async def delete_account(client, headers, password=SEED_PASSWORD, confirm="DELETE"):
    return await client.post("/api/account/delete", headers=headers,
                             json={"password": password, "confirm": confirm})


async def test_export_requires_auth(client):
    r = await client.get("/api/account/export")
    assert r.status_code == 401


async def test_export_contains_user_data_and_files(client):
    email, headers = await signup_verified(client)
    r = await client.post("/api/uploads/avatar", headers=headers,
                          files={"file": ("me.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    avatar_key = r.json()["key"]

    r = await client.get("/api/account/export", headers=headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "data.json" in names
    assert f"files/{avatar_key}" in names
    assert zf.read(f"files/{avatar_key}") == PNG

    raw = zf.read("data.json").decode()
    data = json.loads(raw)
    assert data["profile"]["email"] == email
    assert data["account"]["email"] == email
    # Secrets never leave the server.
    assert "encrypted_password" not in raw
    assert "confirmation_token" not in raw


async def test_export_seeded_candidate(client):
    alice = await login(client, "alice@example.com")
    r = await client.get("/api/account/export", headers=alice)
    assert r.status_code == 200, r.text
    data = json.loads(zipfile.ZipFile(io.BytesIO(r.content)).read("data.json"))
    assert data["profile"]["full_name"]
    assert len(data["applications"]) >= 1
    assert all("job_title" in a for a in data["applications"])
    assert len(data["connections"]) >= 1
    assert any(m["sent_by_me"] for m in data["messages"])


async def test_delete_requires_password_and_confirmation(client):
    alice = await login(client, "alice@example.com")
    r = await delete_account(client, alice, password="wrong-password")
    assert r.status_code == 403
    r = await delete_account(client, alice, confirm="yes")
    assert r.status_code == 400
    # Still there.
    r = await client.get("/api/auth/me", headers=alice)
    assert r.status_code == 200


async def test_platform_admin_cannot_self_delete(client):
    priya = await login(client, "priya@recruit.app")
    r = await delete_account(client, priya)
    assert r.status_code == 403


async def test_candidate_deletion_removes_everything(client):
    from app import db
    from app.services.storage import storage

    # carla is a seeded candidate with an application and a connection that no
    # other test relies on.
    carla = await login(client, "carla@example.com")
    me = (await client.get("/api/auth/me", headers=carla)).json()
    carla_id = me["id"]

    r = await client.post("/api/uploads/resume", headers=carla,
                          files={"file": ("cv.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 200, r.text
    resume_path = storage.root / r.json()["key"]
    assert resume_path.is_file()

    farouk_id = await db.fetchval(
        "select id from public.profiles where email = 'farouk@example.com'")
    r = await client.post("/api/conversations", headers=carla,
                          json={"recipient_id": str(farouk_id), "message": "Hi Farouk"})
    assert r.status_code == 200, r.text
    conversation_id = r.json()["conversation_id"]

    r = await delete_account(client, carla)
    assert r.status_code == 200, r.text
    assert r.json() == {"deleted": True}

    # Existing tokens stop working and the login is gone.
    r = await client.get("/api/auth/me", headers=carla)
    assert r.status_code == 401
    r = await client.post("/api/auth/login",
                          json={"email": "carla@example.com", "password": SEED_PASSWORD})
    assert r.status_code == 401

    for query in (
        "select count(*) from auth.users where id = $1",
        "select count(*) from public.profiles where id = $1",
        "select count(*) from public.applications where candidate_id = $1",
        "select count(*) from public.connections where $1 in (requester_id, addressee_id)",
        "select count(*) from public.messages where sender_id = $1",
    ):
        assert await db.fetchval(query, uuid.UUID(carla_id)) == 0, query
    assert await db.fetchval(
        "select count(*) from public.conversations where id = $1", uuid.UUID(conversation_id)) == 0
    assert not resume_path.exists()

    # The other side of the conversation still has a working inbox.
    farouk = await login(client, "farouk@example.com")
    r = await client.get("/api/conversations", headers=farouk)
    assert r.status_code == 200


async def test_company_owner_must_hand_over_before_deleting(client):
    from app import db

    owner_email, owner = await signup_verified(client, role="employer")
    _, member = await signup_verified(client, role="employer")
    owner_id = (await client.get("/api/auth/me", headers=owner)).json()["id"]
    member_id = (await client.get("/api/auth/me", headers=member)).json()["id"]

    company_id = await db.fetchval(
        """insert into public.companies (name, slug, created_by)
           values ($1, $2, $3) returning id""",
        f"Acct Co {owner_email}", f"acct-{uuid.uuid4().hex[:8]}", uuid.UUID(owner_id))
    await db.execute(
        "insert into public.company_members (company_id, profile_id, role) values ($1, $2, 'recruiter')",
        company_id, uuid.UUID(member_id))
    job_id = await db.fetchval(
        """insert into public.jobs (company_id, title, description, employment_type, status, created_by)
           values ($1, 'Acct job', 'desc', 'full_time', 'open', $2) returning id""",
        company_id, uuid.UUID(owner_id))

    # Sole owner with a teammate still in the company: blocked.
    r = await delete_account(client, owner, password="SuperSecret1!")
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "transfer_ownership"

    # The teammate can leave; jobs stay open because the owner remains.
    r = await delete_account(client, member, password="SuperSecret1!")
    assert r.status_code == 200, r.text
    assert await db.fetchval("select status from public.jobs where id = $1", job_id) == "open"

    # Now the owner is alone: deletion goes through, the company and its job
    # survive (for applicants' history) but the job stops taking applications.
    r = await delete_account(client, owner, password="SuperSecret1!")
    assert r.status_code == 200, r.text
    job = await db.fetchrow("select status, created_by from public.jobs where id = $1", job_id)
    assert job["status"] == "closed"
    assert job["created_by"] is None
    assert await db.fetchval(
        "select created_by from public.companies where id = $1", company_id) is None
