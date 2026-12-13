import uuid

import pytest

from app import db
from app.rate_limit import _limiter
from app.services import emails

from .conftest import login

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    # forgot-password allows 5 requests per 15 min per client; every test
    # here shares one client address.
    _limiter._hits.clear()
    yield
    _limiter._hits.clear()


async def _new_verified_user(client, password="Original123!"):
    email = f"reset-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/auth/signup", json={
        "email": email, "password": password, "full_name": "Reset User", "role": "candidate",
    })
    assert r.status_code == 200, r.text
    r = await client.post("/api/auth/verify-email", json={"token": r.json()["dev_verification_token"]})
    assert r.status_code == 200
    return email


async def test_forgot_and_reset_password_flow(client):
    email = await _new_verified_user(client)
    r = await client.post("/api/auth/login", json={"email": email, "password": "Original123!"})
    old_refresh = r.json()["refresh_token"]

    r = await client.post("/api/auth/forgot-password", json={"email": email.upper()})
    assert r.status_code == 200, r.text
    token = r.json()["dev_reset_token"]

    # The link is emailed through the normal email pipeline.
    sent = emails.outbox(5)[0]
    assert sent["to"].lower() == email
    assert sent["category"] == "password_reset"
    assert f"/reset-password?token={token}" in sent["body"]

    # Only a hash of the token is stored.
    stored = await db.fetchval("select recovery_token from auth.users where email = $1", email)
    assert stored and stored != token

    r = await client.post("/api/auth/reset-password", json={"token": token, "password": "BrandNew456!"})
    assert r.status_code == 200, r.text
    assert emails.outbox(1)[0]["category"] == "security"

    # Old password no longer works, the new one does.
    r = await client.post("/api/auth/login", json={"email": email, "password": "Original123!"})
    assert r.status_code == 401
    await login(client, email, "BrandNew456!")

    # The reset link is single-use.
    r = await client.post("/api/auth/reset-password", json={"token": token, "password": "Another789!"})
    assert r.status_code == 400

    # Sessions issued before the reset can no longer be refreshed.
    r = await client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert r.status_code == 401


async def test_forgot_password_does_not_reveal_unknown_emails(client):
    known = await client.post("/api/auth/forgot-password", json={"email": "bob@example.com"})
    unknown = await client.post(
        "/api/auth/forgot-password", json={"email": f"nobody-{uuid.uuid4().hex[:6]}@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json()["message"] == unknown.json()["message"]
    assert "dev_reset_token" not in unknown.json()


async def test_expired_or_bogus_reset_token_rejected(client):
    email = await _new_verified_user(client)
    r = await client.post("/api/auth/forgot-password", json={"email": email})
    token = r.json()["dev_reset_token"]
    await db.execute(
        "update auth.users set recovery_sent_at = now() - interval '2 hours' where email = $1", email)

    r = await client.post("/api/auth/reset-password", json={"token": token, "password": "BrandNew456!"})
    assert r.status_code == 400
    r = await client.post("/api/auth/reset-password", json={"token": "not-a-token", "password": "BrandNew456!"})
    assert r.status_code == 400
    # Too-short passwords are rejected before the token is checked.
    r = await client.post("/api/auth/reset-password", json={"token": token, "password": "short"})
    assert r.status_code == 422


async def test_newer_reset_request_replaces_older_link(client):
    email = await _new_verified_user(client)
    first = (await client.post("/api/auth/forgot-password", json={"email": email})).json()["dev_reset_token"]
    second = (await client.post("/api/auth/forgot-password", json={"email": email})).json()["dev_reset_token"]

    r = await client.post("/api/auth/reset-password", json={"token": first, "password": "BrandNew456!"})
    assert r.status_code == 400
    r = await client.post("/api/auth/reset-password", json={"token": second, "password": "BrandNew456!"})
    assert r.status_code == 200


async def test_reset_verifies_unconfirmed_email(client):
    email = f"unverified-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/auth/signup", json={
        "email": email, "password": "Original123!", "full_name": "Never Verified", "role": "candidate",
    })
    assert r.status_code == 200
    token = (await client.post("/api/auth/forgot-password", json={"email": email})).json()["dev_reset_token"]
    r = await client.post("/api/auth/reset-password", json={"token": token, "password": "BrandNew456!"})
    assert r.status_code == 200
    await login(client, email, "BrandNew456!")
