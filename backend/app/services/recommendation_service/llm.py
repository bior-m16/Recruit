"""Claude-backed assistant: a tool-calling loop over the assistant data helpers.

Enabled when an Anthropic API key is configured (ANTHROPIC_API_KEY or
RECRUIT_ANTHROPIC_API_KEY). `answer()` returns the same {reply, jobs?} shape
as the rules router, or None when Claude declined / ran out of tool rounds so
the caller can fall back to the rules.

Security notes:
  * Tools never take a user id -- each one reads only the signed-in user's
    data (or public job/event data), bound server-side.
  * Tool results carry only structured fields (titles, statuses, dates), not
    free-text job descriptions, which keeps the prompt-injection surface small.
"""
import json
import logging
from datetime import date, datetime
from decimal import Decimal

from ...config import get_settings
from . import assistant as data
from .engine import get_recommendations

log = logging.getLogger(__name__)

try:  # the SDK is in requirements.txt, but keep the app importable without it
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_JOB_CARDS = 5
MAX_TOKENS = 8000

SYSTEM_PROMPT = """You are Recruit AI, the assistant built into Recruit, a hiring network where \
students and early-career candidates find jobs, employers post roles, and schools run career events.

You help the signed-in user with: finding and comparing open jobs, personalised job \
recommendations, the status of their applications, improving their profile, upcoming career \
events, and questions about Recruit's free tier, trial and Premium plan.

How to work:
- Use the tools to look things up. Never invent jobs, companies, pay, application statuses or \
events; if a tool returns nothing, say so and suggest a next step.
- Whenever a tool returns jobs, the app shows the jobs from your most recent job tool call as \
clickable cards directly under your reply. So keep the reply short: one or two sentences on why \
these fit, and don't repeat every job's details.
- For a search, pass only real keywords in `query` (e.g. "data analyst", not "find me jobs") and \
put employment type, work mode, location and minimum pay in their own fields. If a search finds \
nothing, try once with fewer filters before giving up.
- Recommendations are for candidate accounts only. Employers and school admins can still search \
jobs and ask about events and plans.
- Stay on topics related to Recruit, careers and job hunting; politely decline anything else.
- Write plain text for a small chat panel: no Markdown headings or tables, at most a short \
bulleted list using "•". Keep most replies under 80 words."""

_NULLABLE_STR = {"type": ["string", "null"]}

TOOLS = [
    {
        "name": "search_jobs",
        "description": "Search open, public job postings on Recruit. Returns up to 5 jobs, featured "
                       "and newest first. Every filter is optional; pass null to leave one unset.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string",
                          "description": "Keywords matched against title and description, e.g. "
                                         "'frontend engineer'. Empty string for no keyword filter."},
                "employment_type": {"anyOf": [
                    {"type": "string",
                     "enum": ["full_time", "part_time", "internship", "contract", "temporary"]},
                    {"type": "null"}]},
                "work_mode": {"anyOf": [
                    {"type": "string", "enum": ["onsite", "remote", "hybrid"]}, {"type": "null"}]},
                "location": {**_NULLABLE_STR, "description": "City, state or country substring."},
                "min_pay": {"type": ["number", "null"],
                            "description": "Minimum pay in the posting's currency (annual for "
                                           "salaried roles). Matches jobs whose top of range is at least this."},
            },
            "required": ["query", "employment_type", "work_mode", "location", "min_pay"],
            "additionalProperties": False,
        },
    },
    {
        "name": "recommend_jobs",
        "description": "Top job matches for the signed-in candidate, ranked by fit with their "
                       "skills, preferences and activity. Candidate accounts only.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "list_my_applications",
        "description": "The signed-in user's most recent job applications with their current status.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "get_profile_tips",
        "description": "Concrete gaps in the signed-in user's profile (resume, skills, experience, "
                       "preferences, headline), most important first. Empty list means complete.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "list_upcoming_events",
        "description": "The next upcoming career events (career fairs, info sessions, workshops).",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "get_subscription_info",
        "description": "The signed-in user's current plan (free or Premium/trial) and what Premium includes.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
]

_client = None


def enabled() -> bool:
    return anthropic is not None and bool(get_settings().anthropic_api_key)


def _get_client():
    global _client
    if _client is None:
        s = get_settings()
        _client = anthropic.AsyncAnthropic(
            api_key=s.anthropic_api_key, timeout=s.assistant_timeout_seconds, max_retries=1)
    return _client


def _json(value) -> str:
    def default(o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        return str(o)  # UUIDs and anything else
    return json.dumps(value, default=default, ensure_ascii=False)


def _job_summary(j: dict) -> dict:
    out = {k: j.get(k) for k in ("id", "title", "company_name", "location", "work_mode",
                                 "employment_type", "pay_min", "pay_max", "pay_currency")}
    if j.get("score") is not None:
        out["match_score"] = round(float(j["score"]), 2)
    return out


async def _run_tool(user: dict, name: str, args: dict) -> tuple[str, list[dict] | None]:
    """Returns (tool result JSON, jobs to show as cards or None)."""
    if name == "search_jobs":
        filters = {k: args.get(k) for k in ("employment_type", "work_mode", "location", "min_pay")}
        jobs = await data.search_jobs(args.get("query") or "", filters)
        return _json({"jobs": [_job_summary(j) for j in jobs]}), jobs
    if name == "recommend_jobs":
        if user["role"] != "candidate":
            return _json({"error": "Recommendations are only available to candidate accounts."}), None
        jobs = await get_recommendations(user["id"], limit=MAX_JOB_CARDS)
        return _json({"jobs": [_job_summary(j) for j in jobs]}), jobs
    if name == "list_my_applications":
        return _json({"applications": await data.my_applications(user)}), None
    if name == "get_profile_tips":
        return _json({"tips": await data.profile_gaps(user)}), None
    if name == "list_upcoming_events":
        return _json({"events": await data.upcoming_events()}), None
    if name == "get_subscription_info":
        return _json({"plan": user["effective_tier"], "summary": data.subscription_summary(user)}), None
    raise ValueError(f"Unknown tool {name!r}")


def _user_context(user: dict) -> str:
    first = (user.get("full_name") or "").split(" ")[0] or "there"
    return (f"Signed-in user: first name {first}; account role {user['role']}; "
            f"plan {user['effective_tier']}; today is {date.today():%A %B %d, %Y}.")


def _build_messages(history: list[dict], message: str) -> list[dict]:
    """Turn the client-supplied transcript into a valid alternating message list.

    History is plain text only (no tool calls or thinking), starts with a user
    turn, and consecutive same-role turns are merged.
    """
    msgs: list[dict] = []
    for turn in history:
        role, text = turn.get("role"), (turn.get("content") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        if not msgs and role == "assistant":
            continue  # drop the canned greeting
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + text
        else:
            msgs.append({"role": role, "content": text})
    if msgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] += "\n\n" + message
    else:
        msgs.append({"role": "user", "content": message})
    return msgs


async def answer(user: dict, message: str, history: list[dict]) -> dict | None:
    s = get_settings()
    client = _get_client()
    messages = _build_messages(history, message)
    # Static prompt first (cached together with the tool definitions), the
    # per-user context after the breakpoint.
    system = [
        {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": _user_context(user)},
    ]
    jobs: list[dict] | None = None

    for _ in range(s.assistant_max_tool_rounds + 1):
        response = await client.beta.messages.create(
            model=s.assistant_model,
            max_tokens=MAX_TOKENS,
            system=system,
            tools=TOOLS,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": s.assistant_effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )

        if response.stop_reason == "refusal":
            log.info("Claude declined assistant request (%s)", getattr(response, "stop_details", None))
            return None

        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                try:
                    content, found = await _run_tool(user, block.name, block.input or {})
                    if found is not None:
                        jobs = found
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": content})
                except Exception:
                    log.exception("Assistant tool %s failed", block.name)
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": "That lookup failed. Tell the user it's unavailable "
                                               "right now.", "is_error": True})
            messages.append({"role": "user", "content": results})
            continue

        reply = "".join(b.text for b in response.content if b.type == "text").strip()
        if not reply:
            return None
        out = {"reply": reply}
        if jobs:
            out["jobs"] = jobs[:MAX_JOB_CARDS]
        return out

    log.warning("Claude assistant hit the tool-round limit; falling back to rules")
    return None
