import hashlib
import hmac
import json
import time
import uuid

import pytest

from app import db
from app.config import get_settings
from app.services import payments

from .conftest import login

WEBHOOK_SECRET = "whsec_test_secret"
ALICE_ID = "20000000-0000-0000-0000-000000000001"
VERTEX_ID = "30000000-0000-0000-0000-000000000003"  # free company owned by isabel


@pytest.fixture()
def stripe_env(monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_dummy")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setenv("STRIPE_PRICE_CANDIDATE", "price_candidate")
    monkeypatch.setenv("STRIPE_PRICE_EMPLOYER", "price_employer")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def fake_stripe(monkeypatch, stripe_env):
    """In-memory stand-in for the Stripe API."""
    state = {"checkouts": [], "subscriptions": {}, "sessions": {}}

    async def create_checkout_session(params):
        state["checkouts"].append(params)
        return {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"}

    async def retrieve_subscription(sub_id):
        return dict(state["subscriptions"][sub_id])

    async def retrieve_checkout_session(session_id):
        return dict(state["sessions"][session_id])

    async def create_portal_session(customer_id, return_url):
        return {"url": f"https://billing.stripe.com/p/session/{customer_id}"}

    monkeypatch.setattr(payments, "create_checkout_session", create_checkout_session)
    monkeypatch.setattr(payments, "retrieve_subscription", retrieve_subscription)
    monkeypatch.setattr(payments, "retrieve_checkout_session", retrieve_checkout_session)
    monkeypatch.setattr(payments, "create_portal_session", create_portal_session)
    return state


def _signed(event: dict) -> tuple[bytes, dict]:
    payload = json.dumps(event).encode()
    ts = int(time.time())
    sig = hmac.new(WEBHOOK_SECRET.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"stripe-signature": f"t={ts},v1={sig}", "content-type": "application/json"}


def _event(type_: str, obj: dict) -> dict:
    return {"id": f"evt_{uuid.uuid4().hex}", "object": "event", "type": type_,
            "data": {"object": obj}}


async def _post_event(client, event):
    payload, headers = _signed(event)
    return await client.post("/api/billing/webhook", content=payload, headers=headers)


async def _reset(table: str, owner_id: str, status: str = "free"):
    await db.execute(
        f"""update public.{table} set subscription_status = $2, stripe_customer_id = null,
                stripe_subscription_id = null where id = $1""", owner_id, status)


async def test_checkout_unavailable_without_keys(client):
    alice = await login(client, "alice@example.com")
    status = (await client.get("/api/billing/status", headers=alice)).json()
    assert status["checkout_available"] is False
    r = await client.post("/api/billing/checkout", json={}, headers=alice)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "checkout_unavailable"


async def test_candidate_checkout_session(client, fake_stripe):
    await _reset("profiles", ALICE_ID)
    alice = await login(client, "alice@example.com")
    assert (await client.get("/api/billing/status", headers=alice)).json()["checkout_available"]
    r = await client.post("/api/billing/checkout", json={}, headers=alice)
    assert r.status_code == 200, r.text
    assert r.json()["url"].startswith("https://checkout.stripe.com/")
    params = fake_stripe["checkouts"][-1]
    assert params["mode"] == "subscription"
    assert params["line_items"] == [{"price": "price_candidate", "quantity": 1}]
    assert params["subscription_data"]["metadata"]["owner_id"] == ALICE_ID
    assert params["customer_email"] == "alice@example.com"
    assert "{CHECKOUT_SESSION_ID}" in params["success_url"]


async def test_employer_checkout_requires_company_owner(client, fake_stripe):
    await _reset("companies", VERTEX_ID)
    isabel = await login(client, "isabel@vertexrobotics.io")
    r = await client.post("/api/billing/checkout", json={}, headers=isabel)
    assert r.status_code == 400
    r = await client.post("/api/billing/checkout", json={"company_id": VERTEX_ID}, headers=isabel)
    assert r.status_code == 200, r.text
    params = fake_stripe["checkouts"][-1]
    assert params["line_items"][0]["price"] == "price_employer"
    assert params["metadata"]["owner_type"] == "company"

    # A member of another company can't buy (or manage) Vertex's plan.
    grace = await login(client, "grace@nimbuscloud.io")
    r = await client.post("/api/billing/checkout", json={"company_id": VERTEX_ID}, headers=grace)
    assert r.status_code == 403


async def test_webhook_rejects_bad_signature(client, stripe_env):
    payload = json.dumps(_event("checkout.session.completed", {})).encode()
    r = await client.post("/api/billing/webhook", content=payload,
                          headers={"stripe-signature": "t=1,v1=deadbeef"})
    assert r.status_code == 400


async def test_webhook_activates_then_cancels_candidate(client, fake_stripe):
    await _reset("profiles", ALICE_ID)
    meta = {"owner_type": "profile", "owner_id": ALICE_ID}
    fake_stripe["subscriptions"]["sub_A"] = {
        "id": "sub_A", "status": "active", "customer": "cus_A", "metadata": meta}
    session = {"id": "cs_A", "mode": "subscription", "subscription": "sub_A",
               "customer": "cus_A", "client_reference_id": f"profile:{ALICE_ID}", "metadata": meta}

    event = _event("checkout.session.completed", session)
    r = await _post_event(client, event)
    assert r.status_code == 200, r.text

    alice = await login(client, "alice@example.com")
    me = (await client.get("/api/auth/me", headers=alice)).json()
    assert me["subscription_status"] == "active"
    assert me["effective_tier"] == "premium"
    row = await db.fetchrow(
        "select stripe_customer_id, stripe_subscription_id from public.profiles where id = $1", ALICE_ID)
    assert (row["stripe_customer_id"], row["stripe_subscription_id"]) == ("cus_A", "sub_A")

    # Replaying the same event is a no-op.
    r = await _post_event(client, event)
    assert r.json().get("duplicate") is True

    # Already subscribed: checkout refuses, the portal works instead.
    r = await client.post("/api/billing/checkout", json={}, headers=alice)
    assert r.status_code == 409
    r = await client.post("/api/billing/portal", json={}, headers=alice)
    assert r.status_code == 200 and r.json()["url"].endswith("cus_A")

    # Card fails -> past_due -> free tier.
    fake_stripe["subscriptions"]["sub_A"]["status"] = "past_due"
    await _post_event(client, _event("customer.subscription.updated", {"id": "sub_A"}))
    me = (await client.get("/api/auth/me", headers=alice)).json()
    assert me["subscription_status"] == "past_due" and me["effective_tier"] == "free"

    # Cancelled.
    fake_stripe["subscriptions"]["sub_A"]["status"] = "canceled"
    await _post_event(client, _event("customer.subscription.deleted", {"id": "sub_A"}))
    me = (await client.get("/api/auth/me", headers=alice)).json()
    assert me["subscription_status"] == "canceled"
    await _reset("profiles", ALICE_ID)


async def test_stale_event_for_old_subscription_is_ignored(client, fake_stripe):
    await _reset("profiles", ALICE_ID)
    await db.execute(
        """update public.profiles set subscription_status = 'active',
               stripe_customer_id = 'cus_A', stripe_subscription_id = 'sub_new' where id = $1""",
        ALICE_ID)
    fake_stripe["subscriptions"]["sub_old"] = {
        "id": "sub_old", "status": "canceled", "customer": "cus_A",
        "metadata": {"owner_type": "profile", "owner_id": ALICE_ID}}
    await _post_event(client, _event("customer.subscription.deleted", {"id": "sub_old"}))
    status = await db.fetchval("select subscription_status from public.profiles where id = $1", ALICE_ID)
    assert status == "active"
    await _reset("profiles", ALICE_ID)


async def test_company_webhook_and_confirm(client, fake_stripe):
    await _reset("companies", VERTEX_ID)
    meta = {"owner_type": "company", "owner_id": VERTEX_ID}
    fake_stripe["subscriptions"]["sub_V"] = {
        "id": "sub_V", "status": "active", "customer": "cus_V", "metadata": meta}
    fake_stripe["sessions"]["cs_V"] = {
        "id": "cs_V", "mode": "subscription", "subscription": "sub_V", "customer": "cus_V",
        "client_reference_id": f"company:{VERTEX_ID}", "metadata": meta}

    # Someone outside the company can't confirm it.
    alice = await login(client, "alice@example.com")
    r = await client.post("/api/billing/checkout/confirm", json={"session_id": "cs_V"}, headers=alice)
    assert r.status_code == 403

    isabel = await login(client, "isabel@vertexrobotics.io")
    r = await client.post("/api/billing/checkout/confirm", json={"session_id": "cs_V"}, headers=isabel)
    assert r.status_code == 200, r.text
    assert r.json()["subscription_status"] == "active"
    status = (await client.get("/api/billing/status", headers=isabel)).json()
    vertex = next(c for c in status["companies"] if c["id"] == VERTEX_ID)
    assert vertex["subscription_status"] == "active" and vertex["has_billing_account"]
    await _reset("companies", VERTEX_ID)
