import pytest

from .conftest import login

pytestmark = pytest.mark.asyncio

FIRMWARE_JOB = "40000000-0000-0000-0000-000000000008"      # open, no questions
CLOSED_JOB = "40000000-0000-0000-0000-000000000007"        # closed co-op
NIMBUS_BACKEND_JOB = "40000000-0000-0000-0000-000000000001"  # has required questions
Q_WHY = "90000000-0000-0000-0000-000000000001"
Q_AUTH = "90000000-0000-0000-0000-000000000002"


async def test_apply_and_duplicate_rejected(client):
    brian = await login(client, "brian@example.com")
    r = await client.post("/api/applications", headers=brian, json={
        "job_id": FIRMWARE_JOB, "cover_note": "Embedded C background, happy to share projects.",
    })
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    # Resume snapshot is taken at apply time.
    assert r.json()["resume_url_snapshot"]

    r = await client.post("/api/applications", headers=brian, json={"job_id": FIRMWARE_JOB})
    assert r.status_code == 409


async def test_apply_to_closed_job_rejected(client):
    alice = await login(client, "alice@example.com")
    r = await client.post("/api/applications", headers=alice, json={"job_id": CLOSED_JOB})
    assert r.status_code == 409


async def test_required_questions_enforced(client):
    david = await login(client, "david@example.com")
    r = await client.post("/api/applications", headers=david, json={
        "job_id": NIMBUS_BACKEND_JOB, "answers": {},
    })
    assert r.status_code == 400
    assert "Missing required answers" in r.json()["detail"]

    r = await client.post("/api/applications", headers=david, json={
        "job_id": NIMBUS_BACKEND_JOB,
        "answers": {Q_WHY: "I love infrastructure work.", Q_AUTH: "Yes"},
    })
    assert r.status_code == 200, r.text


async def test_employer_pipeline_and_status_change(client):
    grace = await login(client, "grace@nimbuscloud.io")
    r = await client.get(f"/api/applications/job/{NIMBUS_BACKEND_JOB}", headers=grace)
    assert r.status_code == 200
    applicants = r.json()["applicants"]
    assert applicants

    app_id = applicants[0]["id"]
    r = await client.post(f"/api/applications/{app_id}/status", headers=grace,
                          json={"status": "interviewing"})
    assert r.status_code == 200

    # Employers can't set candidate-only statuses.
    r = await client.post(f"/api/applications/{app_id}/status", headers=grace,
                          json={"status": "withdrawn"})
    assert r.status_code == 400

    # A different company's employer can't touch this pipeline.
    hassan = await login(client, "hassan@brightpath.io")
    r = await client.get(f"/api/applications/job/{NIMBUS_BACKEND_JOB}", headers=hassan)
    assert r.status_code == 403


async def test_candidate_sees_status_and_can_withdraw(client):
    brian = await login(client, "brian@example.com")
    r = await client.get("/api/applications/mine", headers=brian)
    assert r.status_code == 200
    mine = r.json()
    firmware = next(a for a in mine if a["job_id"] == FIRMWARE_JOB)

    r = await client.post(f"/api/applications/{firmware['id']}/withdraw", headers=brian)
    assert r.status_code == 200
    r = await client.get("/api/applications/mine", headers=brian)
    assert next(a for a in r.json() if a["job_id"] == FIRMWARE_JOB)["status"] == "withdrawn"


async def test_free_tier_monthly_application_cap(client):
    from app import db

    elena = await login(client, "elena@example.com")
    # Simulate a fully-used monthly allowance (free limit = 10).
    await db.execute(
        """insert into public.feature_usage (profile_id, feature_key, count, period_start)
           values ('20000000-0000-0000-0000-000000000005', 'applications_this_month', 10,
                   date_trunc('month', now())::date)
           on conflict (profile_id, feature_key, period_start) where profile_id is not null
           do update set count = 10""")
    r = await client.post("/api/applications", headers=elena, json={"job_id": FIRMWARE_JOB})
    assert r.status_code == 402
    assert r.json()["detail"]["code"] == "upgrade_required"
