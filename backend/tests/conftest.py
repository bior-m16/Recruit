import os
import subprocess
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

REPO_ROOT = Path(__file__).resolve().parents[2]

# Must be set before app modules import Settings.
os.environ["RECRUIT_DATABASE_URL"] = "postgresql://recruit_app:recruit_app@127.0.0.1:5432/recruit_test"
os.environ["RECRUIT_BACKGROUND_JOBS_ENABLED"] = "false"
os.environ["RECRUIT_CACHE_ENABLED"] = "false"
# dev_mode now defaults to False; tests rely on dev verification tokens.
os.environ["RECRUIT_DEV_MODE"] = "true"
# Ensure a developer's real key in backend/.env can't make tests send email.
os.environ["RESEND_API_KEY"] = ""
os.environ["RECRUIT_RESEND_API_KEY"] = ""
# ...and that a real Anthropic key can't make tests call Claude.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["RECRUIT_ANTHROPIC_API_KEY"] = ""


@pytest.fixture(scope="session", autouse=True)
def database():
    """Fresh schema + seed for every test session."""
    subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "setup_db.sh"), "recruit_test", "--seed"],
        check=True, capture_output=True,
    )


@pytest_asyncio.fixture()
async def client():
    from app import db
    from app.main import app

    await db.init_pool()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await db.close_pool()


SEED_PASSWORD = "Password123!"


async def login(client: httpx.AsyncClient, email: str, password: str = SEED_PASSWORD) -> dict:
    r = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """The login limiter is in-process and shared by every test, so a growing
    suite would trip it. Start each test with a clean slate."""
    from app.rate_limit import _limiter

    _limiter._hits.clear()
    yield
