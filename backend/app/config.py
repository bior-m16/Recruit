from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings

DEV_JWT_SECRET = "dev-secret-change-me"


class Settings(BaseSettings):
    """App configuration. Every value can be overridden via environment
    variables (or backend/.env); defaults target the local dev setup created
    by scripts/setup_db.sh. See backend/.env.example for the full list."""

    database_url: str = "postgresql://recruit_app:recruit_app@127.0.0.1:5432/recruit_dev"
    # Refused at startup when dev_mode is off -- see main.py lifespan guard.
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    password_reset_minutes: int = 60

    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_enabled: bool = True

    upload_dir: str = "uploads"
    # Comma-separated list of allowed browser origins (CORS) -- also used to
    # build email links (the first entry). In production set this to the real
    # deployed frontend URL(s), e.g. "https://recruit.vercel.app".
    frontend_origin: str = "http://localhost:5173"

    # Email delivery. When resend_api_key is set, emails go out via Resend;
    # when empty, they only land in the in-memory outbox (visible to platform
    # admins at /api/admin/outbox). Accepts plain RESEND_API_KEY as well as
    # the RECRUIT_-prefixed name so an existing .env works unchanged.
    resend_api_key: str = Field(
        "", validation_alias=AliasChoices("RESEND_API_KEY", "RECRUIT_RESEND_API_KEY"))
    # Sender must be a Resend-verified domain; onboarding@resend.dev works
    # out of the box for testing (delivers only to your own Resend account
    # email until a domain is verified).
    email_from: str = Field(
        "Recruit <onboarding@resend.dev>",
        validation_alias=AliasChoices("EMAIL_FROM", "RECRUIT_EMAIL_FROM"))

    # Stripe (Premium checkout). Leave the secret key empty to disable
    # checkout entirely (the Upgrade screen then says payments aren't set up,
    # and a platform admin can still flip plans by hand). Use sk_test_... keys
    # until you're ready to take real money. Plain STRIPE_* names work too.
    stripe_secret_key: str = Field(
        "", validation_alias=AliasChoices("STRIPE_SECRET_KEY", "RECRUIT_STRIPE_SECRET_KEY"))
    # Signing secret of the webhook endpoint (whsec_...): from the Stripe
    # dashboard, or printed by `stripe listen` when testing locally.
    stripe_webhook_secret: str = Field(
        "", validation_alias=AliasChoices("STRIPE_WEBHOOK_SECRET", "RECRUIT_STRIPE_WEBHOOK_SECRET"))
    # Recurring Price ids (price_...) for each plan.
    stripe_price_candidate: str = Field(
        "", validation_alias=AliasChoices("STRIPE_PRICE_CANDIDATE", "RECRUIT_STRIPE_PRICE_CANDIDATE"))
    stripe_price_employer: str = Field(
        "", validation_alias=AliasChoices("STRIPE_PRICE_EMPLOYER", "RECRUIT_STRIPE_PRICE_EMPLOYER"))

    # AI assistant ("Recruit AI"). With an Anthropic API key set, the chat
    # assistant runs on Claude with tool access to jobs/applications/profile
    # data; without one it uses the built-in rules router. Accepts plain
    # ANTHROPIC_API_KEY as well as the RECRUIT_-prefixed name.
    anthropic_api_key: str = Field(
        "", validation_alias=AliasChoices("ANTHROPIC_API_KEY", "RECRUIT_ANTHROPIC_API_KEY"))
    assistant_model: str = "claude-opus-5-5"
    # low | medium | high | xhigh | max. "low" keeps chat replies quick/cheap.
    assistant_effort: str = "low"
    assistant_max_tool_rounds: int = 5
    assistant_timeout_seconds: float = 45.0

    # Monetization knobs (see MONETIZATION docs)
    trial_days: int = 3
    free_applications_per_month: int = 10
    free_saved_searches: int = 3
    free_active_job_postings: int = 2

    # Background jobs (seconds). Digest cadence per tier is enforced inside
    # the job; these control how often the loops wake up.
    digest_interval_seconds: int = 120
    saved_search_alert_interval_seconds: int = 300
    premium_digest_min_gap_seconds: int = 300      # "real-time" tier
    free_digest_min_gap_seconds: int = 7 * 24 * 3600  # weekly tier
    # "Event starts in 1 hour" reminders: how often the loop wakes, and how
    # far ahead of start_time attendees are reminded.
    event_reminder_interval_seconds: int = 60
    event_reminder_lead_seconds: int = 3600

    background_jobs_enabled: bool = True
    # Dev conveniences: /api/dev/* routes and email-verification tokens in
    # API responses. OFF unless explicitly enabled -- never set in production.
    dev_mode: bool = False

    model_config = {"env_file": ".env", "env_prefix": "RECRUIT_", "populate_by_name": True}

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def primary_frontend_origin(self) -> str:
        return self.cors_origins[0] if self.cors_origins else "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
