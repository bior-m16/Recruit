import uuid

import pytest

from .conftest import login

pytestmark = pytest.mark.asyncio

NIMBUS = "30000000-0000-0000-0000-000000000001"   # verified, premium
VERTEX = "30000000-0000-0000-0000-000000000003"   # pending verification, free tier


async def test_job_create_publish_and_search(client):
    grace = await login(client, "grace@nimbuscloud.io")
    marker = uuid.uuid4().hex[:8]

    r = await client.post("/api/jobs", headers=grace, json={
        "company_id": NIMBUS,
        "title": f"Staff Distributed Systems Engineer {marker}",
        "description": "Own consensus and replication layers for our multi-region control plane.",
        "location": "Remote (US)",
        "work_mode": "remote",
        "employment_type": "full_time",
        "pay_min": 180000, "pay_max": 240000,
    })
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["status"] == "draft"

    # Drafts are invisible to candidates.
    alice = await login(client, "alice@example.com")
    r = await client.get(f"/api/jobs/{job['id']}", headers=alice)
    assert r.status_code == 404

    r = await client.post(f"/api/jobs/{job['id']}/status?status=open", headers=grace)
    assert r.status_code == 200

    r = await client.get(f"/api/jobs/search?q={marker}", headers=alice)
    assert r.status_code == 200
    found = r.json()["jobs"]
    assert len(found) == 1
    # Verification status rides along so the UI can show the unverified badge.
    assert found[0]["verification_status"] == "verified"

    # Candidate views bump view_count; staff views don't.
    r = await client.get(f"/api/jobs/{job['id']}", headers=alice)
    assert r.status_code == 200
    r = await client.get(f"/api/jobs/{job['id']}", headers=grace)
    assert r.json()["view_count"] == 1


async def test_unverified_company_flag_in_search(client):
    alice = await login(client, "alice@example.com")
    r = await client.get("/api/jobs/search?q=robotics", headers=alice)
    jobs = [j for j in r.json()["jobs"] if j["company_id"] == VERTEX]
    assert jobs and all(j["verification_status"] != "verified" for j in jobs)


async def test_non_member_cannot_post_for_company(client):
    hassan = await login(client, "hassan@brightpath.io")  # BrightPath, not Nimbus
    r = await client.post("/api/jobs", headers=hassan, json={
        "company_id": NIMBUS,
        "title": "Sneaky posting attempt",
        "description": "This should be rejected by company-role checks.",
        "employment_type": "full_time",
    })
    assert r.status_code == 403


async def test_free_tier_open_postings_cap(client):
    # Vertex (free tier) already has 2 open jobs seeded -- the free cap.
    isabel = await login(client, "isabel@vertexrobotics.io")
    r = await client.post("/api/jobs", headers=isabel, json={
        "company_id": VERTEX,
        "title": "Third Simultaneous Posting",
        "description": "Free tier should not allow a third open posting.",
        "employment_type": "full_time",
    })
    assert r.status_code == 200
    job_id = r.json()["id"]

    r = await client.post(f"/api/jobs/{job_id}/status?status=open", headers=isabel)
    assert r.status_code == 402
    assert r.json()["detail"]["code"] == "upgrade_required"


async def test_featured_listing_is_premium_gated(client):
    isabel = await login(client, "isabel@vertexrobotics.io")
    r = await client.post("/api/jobs", headers=isabel, json={
        "company_id": VERTEX,
        "title": "Boosted posting attempt",
        "description": "Featured listings are premium-only for free companies.",
        "employment_type": "contract",
        "is_featured": True,
    })
    assert r.status_code == 402


async def test_save_and_unsave_job(client):
    alice = await login(client, "alice@example.com")
    job_id = "40000000-0000-0000-0000-000000000006"
    r = await client.post(f"/api/jobs/{job_id}/save", headers=alice)
    assert r.status_code == 200
    r = await client.get("/api/jobs/saved", headers=alice)
    assert any(j["id"] == job_id for j in r.json())
    r = await client.delete(f"/api/jobs/{job_id}/save", headers=alice)
    assert r.status_code == 200
    r = await client.get("/api/jobs/saved", headers=alice)
    assert not any(j["id"] == job_id for j in r.json())
