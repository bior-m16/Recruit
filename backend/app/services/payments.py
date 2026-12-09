"""Thin wrapper around the Stripe API.

Every call to Stripe goes through this module so the rest of the app (and
the tests, which monkeypatch these functions) never touch the SDK directly.
"""
import stripe

from ..config import get_settings


class PaymentsNotConfigured(RuntimeError):
    pass


def checkout_enabled() -> bool:
    s = get_settings()
    return bool(s.stripe_secret_key and s.stripe_price_candidate and s.stripe_price_employer)


def _client() -> stripe.StripeClient:
    key = get_settings().stripe_secret_key
    if not key:
        raise PaymentsNotConfigured("STRIPE_SECRET_KEY is not set")
    return stripe.StripeClient(key, http_client=stripe.HTTPXClient())


async def create_checkout_session(params: dict) -> dict:
    session = await _client().v1.checkout.sessions.create_async(params=params)
    return session.to_dict()


async def retrieve_checkout_session(session_id: str) -> dict:
    session = await _client().v1.checkout.sessions.retrieve_async(session_id)
    return session.to_dict()


async def retrieve_subscription(subscription_id: str) -> dict:
    sub = await _client().v1.subscriptions.retrieve_async(subscription_id)
    return sub.to_dict()


async def create_portal_session(customer_id: str, return_url: str) -> dict:
    session = await _client().v1.billing_portal.sessions.create_async(
        params={"customer": customer_id, "return_url": return_url})
    return session.to_dict()


def construct_event(payload: bytes, sig_header: str | None) -> dict:
    """Verifies the Stripe-Signature header and returns the event as a dict.
    Raises ValueError / stripe.SignatureVerificationError on a bad request."""
    secret = get_settings().stripe_webhook_secret
    if not secret:
        raise PaymentsNotConfigured("STRIPE_WEBHOOK_SECRET is not set")
    event = stripe.Webhook.construct_event(payload, sig_header, secret)
    return event.to_dict()
