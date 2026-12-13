import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings


def hash_password(password: str) -> str:
    # $2b$ output; pgcrypto's crypt(..., gen_salt('bf')) in seed.sql emits
    # $2a$ -- bcrypt.checkpw verifies both, so seeded and app-created users
    # share one verification path.
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def _make_token(sub: str, token_type: str, lifetime: timedelta) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def create_access_token(user_id: str) -> str:
    return _make_token(user_id, "access", timedelta(minutes=get_settings().access_token_minutes))


def create_refresh_token(user_id: str) -> str:
    return _make_token(user_id, "refresh", timedelta(days=get_settings().refresh_token_days))


def decode_token(token: str, expected_type: str) -> str | None:
    """Returns the user id, or None if invalid/expired/wrong type."""
    payload = decode_token_payload(token, expected_type)
    return payload.get("sub") if payload else None


def decode_token_payload(token: str, expected_type: str) -> dict | None:
    """Like decode_token, but returns the full claims (sub, iat, exp)."""
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != expected_type:
        return None
    return payload


def generate_email_token() -> str:
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    """Password-reset tokens are stored hashed, so a database leak can't be
    turned into account takeovers. Tokens are 256-bit random, so a plain
    SHA-256 (no salt / slow hash) is sufficient."""
    return hashlib.sha256(token.encode()).hexdigest()
