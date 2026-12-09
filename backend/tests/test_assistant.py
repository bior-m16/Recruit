"""Recruit AI assistant: rules fallback and the Claude tool-calling loop.

The Claude client is replaced by a scripted fake, so these tests never call
the real API and need no key.
"""
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app import rate_limit
from app.config import get_settings
from app.services.recommendation_service import llm

from .conftest import login

CHAT = "/api/recommendations/assistant/chat"


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


def resp(stop_reason, *content):
    return SimpleNamespace(stop_reason=stop_reason, content=list(content), stop_details=None)


class FakeMessages:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def create(self, **kwargs):
        # Snapshot: the loop mutates `messages` after each call.
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class FakeClient:
    def __init__(self, script):
        self.beta = SimpleNamespace(messages=FakeMessages(script))


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Each test here logs in; the in-memory login limiter (20 per 15 min per
    client) is shared by the whole session, so reset it rather than starve
    the test modules that run after this one."""
    rate_limit._limiter._hits.clear()
    yield
    rate_limit._limiter._hits.clear()


@pytest.fixture()
def claude(monkeypatch):
    """Turns the Claude backend on with a scripted fake client."""
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")

    def install(*script):
        fake = FakeClient(script)
        monkeypatch.setattr(llm, "_client", fake)
        return fake.beta.messages
    return install


async def test_rules_used_without_api_key(client):
    assert not llm.enabled()
    alice = await login(client, "alice@example.com")
    r = await client.post(CHAT, headers=alice, json={"message": "hello"})
    assert r.status_code == 200, r.text
    assert "Recruit AI" in r.json()["reply"]
    assert r.json()["suggestions"]


async def test_claude_tool_loop_returns_reply_and_job_cards(client, claude):
    fake = claude(
        resp("tool_use", text("Let me look."),
             tool_use("tu_1", "search_jobs", {"query": "", "employment_type": None,
                                              "work_mode": None, "location": None, "min_pay": None})),
        resp("end_turn", text("Here are a few open roles that fit.")),
    )
    alice = await login(client, "alice@example.com")
    r = await client.post(CHAT, headers=alice, json={
        "message": "any jobs?",
        "history": [{"role": "assistant", "content": "Hi! I'm Recruit AI."},
                    {"role": "user", "content": "hi"},
                    {"role": "assistant", "content": "Hello! How can I help?"}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"] == "Here are a few open roles that fit."
    assert 0 < len(body["jobs"]) <= llm.MAX_JOB_CARDS
    assert {"id", "title", "company_name"} <= body["jobs"][0].keys()

    first, second = fake.calls
    assert first["model"] == get_settings().assistant_model
    assert first["fallbacks"] == "default"
    assert first["output_config"] == {"effort": get_settings().assistant_effort}
    # Greeting dropped, history kept, roles alternate, new message last.
    assert [m["role"] for m in first["messages"]] == ["user", "assistant", "user"]
    assert first["messages"][-1]["content"] == "any jobs?"
    # Tool result was sent back for the tool_use id.
    result = second["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "tu_1" and "jobs" in result["content"]


async def test_claude_tools_are_scoped_to_signed_in_user(client, claude):
    fake = claude(
        resp("tool_use", tool_use("tu_1", "list_my_applications", {})),
        resp("end_turn", text("Your applications are listed.")),
    )
    brian = await login(client, "brian@example.com")
    r = await client.post(CHAT, headers=brian, json={"message": "where do my apps stand?"})
    assert r.status_code == 200, r.text
    assert "jobs" not in r.json()
    payload = fake.calls[1]["messages"][-1]["content"][0]["content"]
    assert '"applications"' in payload


async def test_recommendations_refused_for_employer(client, claude):
    fake = claude(
        resp("tool_use", tool_use("tu_1", "recommend_jobs", {})),
        resp("end_turn", text("Recommendations are for candidates.")),
    )
    employer = await login(client, "grace@nimbuscloud.io")
    r = await client.post(CHAT, headers=employer, json={"message": "recommend jobs"})
    assert r.status_code == 200, r.text
    assert "jobs" not in r.json()
    assert "only available to candidate" in fake.calls[1]["messages"][-1]["content"][0]["content"]


async def test_falls_back_to_rules_on_api_error(client, claude):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    claude(anthropic.APIConnectionError(request=request))
    alice = await login(client, "alice@example.com")
    r = await client.post(CHAT, headers=alice, json={"message": "hello"})
    assert r.status_code == 200, r.text
    assert "I'm Recruit AI" in r.json()["reply"]  # rules greeting


async def test_falls_back_to_rules_on_refusal(client, claude):
    claude(resp("refusal"))
    alice = await login(client, "alice@example.com")
    r = await client.post(CHAT, headers=alice, json={"message": "hello"})
    assert r.status_code == 200, r.text
    assert "I'm Recruit AI" in r.json()["reply"]


async def test_tool_round_limit_falls_back(client, claude, monkeypatch):
    monkeypatch.setattr(get_settings(), "assistant_max_tool_rounds", 1)
    loop = resp("tool_use", tool_use("tu_x", "list_upcoming_events", {}))
    claude(loop, loop)
    alice = await login(client, "alice@example.com")
    r = await client.post(CHAT, headers=alice, json={"message": "hello"})
    assert r.status_code == 200, r.text
    assert "I'm Recruit AI" in r.json()["reply"]


def test_build_messages_merges_and_alternates():
    msgs = llm._build_messages(
        [{"role": "user", "content": "a"}, {"role": "user", "content": "b"},
         {"role": "assistant", "content": ""}], "c")
    assert msgs == [{"role": "user", "content": "a\n\nb\n\nc"}]
