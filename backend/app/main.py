import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import get_settings
from .routers import (
    account, admin, applications, auth, billing, companies, connections, dev, events,
    interviews, jobs, messaging, notifications_router, posts, profiles, recommendations,
    reports, school_admin, search, uploads,
)
from .services import event_reminders
from .services.recommendation_service import digests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("recruit")


async def _periodic(interval_seconds: int, job, name: str):
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            await job()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("background job %s failed; continuing", name)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    # Fail safely: never come up in production wearing the dev signing key.
    from .config import DEV_JWT_SECRET
    if not s.dev_mode and s.jwt_secret == DEV_JWT_SECRET:
        raise RuntimeError(
            "RECRUIT_JWT_SECRET is still the dev default. Set a strong secret "
            "(e.g. `openssl rand -hex 32`) before running with dev mode off."
        )
    await db.init_pool()
    tasks = []
    if s.background_jobs_enabled:
        tasks = [
            asyncio.create_task(_periodic(s.digest_interval_seconds,
                                          digests.run_digest_cycle, "job-digests")),
            asyncio.create_task(_periodic(s.saved_search_alert_interval_seconds,
                                          digests.run_saved_search_alerts, "saved-search-alerts")),
            asyncio.create_task(_periodic(s.event_reminder_interval_seconds,
                                          event_reminders.run_event_reminder_cycle, "event-reminders")),
        ]
    yield
    for t in tasks:
        t.cancel()
    await db.close_pool()


app = FastAPI(
    title="Recruit API",
    version="1.0.0",
    description="LinkedIn + Handshake hybrid job-networking platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(account.router)
app.include_router(profiles.router)
app.include_router(companies.router)
app.include_router(jobs.router)
app.include_router(applications.router)
app.include_router(interviews.router)
app.include_router(posts.router)
app.include_router(connections.router)
app.include_router(messaging.router)
app.include_router(events.router)
app.include_router(notifications_router.router)
app.include_router(search.router)
app.include_router(search.schools_router)
app.include_router(reports.router)
app.include_router(admin.router)
app.include_router(school_admin.router)
app.include_router(recommendations.router)
app.include_router(billing.router)
app.include_router(uploads.router)
app.include_router(dev.router)


@app.get("/api/health")
async def health():
    ok = await db.fetchval("select 1")
    return {"status": "ok" if ok == 1 else "degraded"}
