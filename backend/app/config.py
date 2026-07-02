from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """App configuration. Every value can be overridden via environment
    variables (or backend/.env); defaults target the local dev setup created
    by scripts/setup_db.sh."""

    database_url: str = "postgresql://recruit_app:recruit_app@127.0.0.1:5432/recruit_dev"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14

    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_enabled: bool = True

    upload_dir: str = "uploads"
    frontend_origin: str = "http://localhost:5173"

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

    background_jobs_enabled: bool = True
    dev_mode: bool = True  # exposes email-verification links in API responses

    model_config = {"env_file": ".env", "env_prefix": "RECRUIT_"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
