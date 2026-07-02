import uuid

import pytest

from .conftest import login

pytestmark = pytest.mark.asyncio


async def test_signup_verify_login_flow(client):
    email = f"newuser-{uuid.uuid4().hex[:8]}@example.com"

    r = await client.post("/api/auth/signup", json={
        "email": email, "password": "SuperSecret1!", "full_name": "New User", "role": "candidate",
    })
    assert r.status_code == 200, r.text
    token = r.json()["dev_verification_token"]

    # Login is blocked until the email is verified.
    r = await client.post("/api/auth/login", json={"email": email, "password": "SuperSecret1!"})
    assert r.status_code == 403

    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 200
    # Verification tokens are single-use.
    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 400

    headers = await login(client, email, "SuperSecret1!")
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200
    me = r.json()
    assert me["role"] == "candidate"
    assert me["full_name"] == "New User"
    # New accounts start on a full-access 3-day trial.
    assert me["subscription_status"] == "trial"
    assert me["trial_active"] is True
    assert me["effective_tier"] == "premium"


async def test_duplicate_signup_rejected(client):
    r = await client.post("/api/auth/signup", json={
        "email": "alice@example.com", "password": "Whatever123", "full_name": "Imposter",
        "role": "candidate",
    })
    assert r.status_code == 409


async def test_wrong_password_rejected(client):
    r = await client.post("/api/auth/login", json={
        "email": "alice@example.com", "password": "wrong-password",
    })
    assert r.status_code == 401


async def test_refresh_token_flow(client):
    r = await client.post("/api/auth/login", json={
        "email": "alice@example.com", "password": "Password123!",
    })
    refresh = r.json()["refresh_token"]

    r = await client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 200
    new_access = r.json()["access_token"]
    r = await client.get("/api/auth/me", headers={"authorization": f"Bearer {new_access}"})
    assert r.status_code == 200

    # An access token must not be usable as a refresh token.
    access = new_access
    r = await client.post("/api/auth/refresh", json={"refresh_token": access})
    assert r.status_code == 401


async def test_protected_route_requires_token(client):
    r = await client.get("/api/auth/me")
    assert r.status_code == 401
    r = await client.get("/api/auth/me", headers={"authorization": "Bearer garbage"})
    assert r.status_code == 401
