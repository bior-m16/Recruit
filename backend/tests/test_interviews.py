from datetime import datetime, timedelta, timezone

import pytest

from .conftest import login

pytestmark = pytest.mark.asyncio

# Seed: Alice's application to BrightPath's Data Analyst job is already "interviewing".
ALICE_INTERVIEWING_APP = "a0000000-0000-0000-0000-000000000002"
# Seed: Alice's application to Nimbus Cloud is still "applied".
ALICE_APPLIED_APP = "a0000000-0000-0000-0000-000000000001"


def _future(hours: int) -> str:
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return (base + timedelta(days=3, hours=hours)).isoformat()


async def _notification_types(client, headers):
    r = await client.get("/api/notifications?limit=50", headers=headers)
    assert r.status_code == 200, r.text
    return [n["type"] for n in r.json()["notifications"]]


async def test_full_scheduling_flow(client):
    hassan = await login(client, "hassan@brightpath.io")
    alice = await login(client, "alice@example.com")

    r = await client.post(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=hassan, json={
        "slots": [{"starts_at": _future(0)}, {"starts_at": _future(2), "duration_minutes": 45}],
        "location": "https://meet.example.com/brightpath",
    })
    assert r.status_code == 200, r.text
    first, second = r.json()["slots"]
    assert first["status"] == "open" and second["duration_minutes"] == 45
    assert "interview_slots_offered" in await _notification_types(client, alice)

    # Candidate sees both open times and no booking yet.
    r = await client.get(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=alice)
    assert r.status_code == 200
    assert r.json()["booked"] is None
    assert {s["id"] for s in r.json()["slots"]} == {first["id"], second["id"]}

    # Book one; the hiring team is told.
    r = await client.post(f"/api/interview-slots/{first['id']}/book", headers=alice)
    assert r.status_code == 200, r.text
    assert r.json()["slot"]["status"] == "booked"
    assert "interview_booked" in await _notification_types(client, hassan)

    # Only one booking per application.
    r = await client.post(f"/api/interview-slots/{second['id']}/book", headers=alice)
    assert r.status_code == 409

    # Release, then pick the other time instead.
    r = await client.post(f"/api/interview-slots/{first['id']}/release", headers=alice)
    assert r.status_code == 200
    r = await client.post(f"/api/interview-slots/{second['id']}/book", headers=alice)
    assert r.status_code == 200

    # Employer withdraws the booked time; the candidate is told and it disappears.
    r = await client.delete(f"/api/interview-slots/{second['id']}", headers=hassan)
    assert r.status_code == 200
    assert "interview_cancelled" in await _notification_types(client, alice)
    r = await client.get(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=alice)
    assert r.json()["booked"] is None
    assert [s["id"] for s in r.json()["slots"]] == [first["id"]]

    # A cancelled time can't be booked.
    r = await client.post(f"/api/interview-slots/{second['id']}/book", headers=alice)
    assert r.status_code == 409


async def test_offer_requires_interviewing_stage_and_future_times(client):
    grace = await login(client, "grace@nimbuscloud.io")
    r = await client.post(f"/api/applications/{ALICE_APPLIED_APP}/interview-slots", headers=grace,
                          json={"slots": [{"starts_at": _future(5)}]})
    assert r.status_code == 409

    hassan = await login(client, "hassan@brightpath.io")
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    r = await client.post(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=hassan,
                          json={"slots": [{"starts_at": past}]})
    assert r.status_code == 400

    r = await client.post(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=hassan,
                          json={"slots": [{"starts_at": _future(7)}, {"starts_at": _future(7)}]})
    assert r.status_code == 400


async def test_only_the_right_people_can_schedule(client):
    # Another company's recruiter can't offer or see times.
    grace = await login(client, "grace@nimbuscloud.io")
    r = await client.post(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=grace,
                          json={"slots": [{"starts_at": _future(9)}]})
    assert r.status_code == 403
    r = await client.get(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=grace)
    assert r.status_code == 403

    hassan = await login(client, "hassan@brightpath.io")
    r = await client.post(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=hassan,
                          json={"slots": [{"starts_at": _future(11)}]})
    slot_id = r.json()["slots"][0]["id"]

    # Another candidate can't book Alice's slot, and can't see it.
    brian = await login(client, "brian@example.com")
    r = await client.post(f"/api/interview-slots/{slot_id}/book", headers=brian)
    assert r.status_code == 404
    r = await client.get(f"/api/applications/{ALICE_INTERVIEWING_APP}/interview-slots", headers=brian)
    assert r.status_code == 403

    # Employers can't book on a candidate's behalf.
    r = await client.post(f"/api/interview-slots/{slot_id}/book", headers=hassan)
    assert r.status_code == 403
