# Deploying Recruit (closed beta)

Target setup: **backend on Railway**, **frontend on Vercel**, **database on Supabase**.
Sized for a closed beta (~20–50 concurrent users, single backend instance).

---

## 1. Database (Supabase)

1. Create a project at [supabase.com](https://supabase.com) and note the database password.
2. Apply the schema — either `supabase db push` with the CLI (applies everything in
   `supabase/migrations/` in order), or paste each migration file into the SQL editor in
   filename order.
3. **Do not run `supabase/seed.sql` in production** — it creates demo accounts with the
   publicly documented password `Password123!`. If you want demo content in the beta, run it,
   then immediately change or delete the demo accounts (especially `priya@recruit.app` and
   `system@recruit.app`, which are platform admins).
4. Get the connection string from **Project Settings → Database → Connection string →
   “Session pooler”**:

   ```
   postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-REGION.pooler.supabase.com:5432/postgres
   ```

   ⚠️ Use the **pooler** host (`*.pooler.supabase.com`), not the direct
   `db.*.supabase.co` host — the direct connection is IPv6-only and fails from Railway and
   most home/hosting networks. The backend already sets `statement_cache_size=0` so it works
   through PgBouncer. Session mode (port 5432) is preferred; transaction mode (port 6543)
   also works.

You need one platform-admin account for the admin dashboard: sign up normally in the app,
then in the Supabase SQL editor:

```sql
update public.profiles set role = 'platform_admin' where email = 'you@yourdomain.com';
```

(Along with a `system@recruit.app`-style admin profile if you skipped the seed — automated
moderation attributes its actions to the oldest platform admin, so one admin is enough.)

## 2. Backend (Railway)

1. New project → **Deploy from GitHub repo**, pick this repo.
2. Settings → **Root Directory: `backend`**. Railway detects `backend/Dockerfile` and builds
   it; the container runs `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. No further
   start-command config needed.
3. Variables — set these (Service → Variables):

   | Variable | Value |
   |---|---|
   | `RECRUIT_DATABASE_URL` | the Supabase **pooler** string from step 1 |
   | `RECRUIT_JWT_SECRET` | output of `openssl rand -hex 32` — **required**; the app refuses to boot on the dev default |
   | `RECRUIT_FRONTEND_ORIGIN` | your deployed frontend URL, e.g. `https://recruit-yourname.vercel.app` (comma-separate several origins if you also use Vercel preview URLs) |
   | `RESEND_API_KEY` | your Resend key (real email delivery — see §4) |
   | `EMAIL_FROM` | `Recruit <you@your-verified-domain.com>` once your domain is verified in Resend |
   | `RECRUIT_DEV_MODE` | leave **unset** (defaults to `false`) |
   | `RECRUIT_CACHE_ENABLED` | `false` (no Redis on Railway; the app falls back to in-memory automatically, this just skips the connection attempt) |

4. **File uploads:** attach a Railway **Volume** mounted at `/app/uploads` (resumes, avatars,
   logos are written there). Without it, uploaded files disappear on each redeploy.
5. Settings → Networking → **Generate Domain**. Note the URL — the frontend needs it.
6. Verify: `curl https://YOUR-BACKEND.up.railway.app/api/health` → `{"status":"ok"}`, and
   confirm `https://YOUR-BACKEND.up.railway.app/api/dev/outbox` returns **404**.

## 3. Frontend (Vercel)

1. New project → import the repo → **Root Directory: `frontend`**.
2. Framework preset **Vite** (Build command `npm run build`, output directory `dist` — the
   defaults). `frontend/vercel.json` is already in the repo and rewrites all non-asset paths
   to `index.html` so client-side routes like `/jobs/123` work on refresh.
3. Environment variable:

   | Variable | Value |
   |---|---|
   | `VITE_API_BASE` | the Railway backend URL, e.g. `https://recruit-backend.up.railway.app` (https, no trailing slash) |

   This routes all API calls, file URLs, **and the WebSocket** (`wss://…/ws`) to the backend.
   Unset (local dev), the app uses same-origin paths and the Vite proxy.
4. Deploy, then set that Vercel URL as `RECRUIT_FRONTEND_ORIGIN` on Railway (step 2.3) and
   redeploy the backend so CORS and email links line up.

## 4. Email for the closed beta

`app/services/emails.py` has a single `send()` entry point; both options below are already
implemented and switch automatically:

- **Option B — real delivery via Resend (in effect when `RESEND_API_KEY` is set).**
  Create a key at [resend.com](https://resend.com) (free tier: 100 emails/day). Until you
  verify a domain, keep `EMAIL_FROM` at the default `onboarding@resend.dev` — but note Resend
  only delivers that sender **to your own account email**, so for real testers verify a
  domain (Resend → Domains, add 2 DNS records) and set
  `EMAIL_FROM=Recruit <hello@yourdomain.com>`. Delivery failures never break signup — the
  email is still recorded in the outbox with its failure status.

- **Option A — no email provider (in effect when `RESEND_API_KEY` is empty).**
  Emails are recorded in an in-memory outbox only. As a platform admin, fetch verification
  links yourself and hand them to testers:

  ```
  GET https://YOUR-BACKEND/api/admin/outbox   (Bearer token of a platform_admin account)
  ```

  ⚠️ **Beta-only workaround.** The outbox is in-memory (cleared on redeploy/restart, single
  instance only) and manually forwarding auth links doesn't scale past a handful of trusted
  testers. Fine for this closed beta; switch to Option B (just add the key) before letting
  strangers sign up.

The admin outbox route works in both modes and shows per-email delivery status — useful for
debugging Resend issues too.

## 4b. Payments (Stripe)

Premium is sold through Stripe Checkout (subscriptions). Job seekers buy for themselves;
employers buy per company (company owners only). Without keys the Upgrade screen says
payments aren't set up and admins can still switch plans by hand.

1. In the Stripe dashboard (stay in **test mode** until launch), create a "Premium" product
   with two recurring prices: one for job seekers, one for employers.
2. Set on Railway: `STRIPE_SECRET_KEY` (`sk_test_...`), `STRIPE_PRICE_CANDIDATE`,
   `STRIPE_PRICE_EMPLOYER` (`price_...`).
3. Developers → Webhooks → add endpoint `https://<railway-backend>/api/billing/webhook`,
   events `checkout.session.completed`, `customer.subscription.created`,
   `customer.subscription.updated`, `customer.subscription.deleted`. Put its signing secret
   in `STRIPE_WEBHOOK_SECRET`.
4. Settings → Billing → Customer portal: activate it (powers "Manage billing": card
   changes, invoices, cancel).
5. Test: upgrade with card `4242 4242 4242 4242`, confirm the plan flips to Premium, then
   cancel from Manage billing and confirm it drops back.

Locally: `stripe listen --forward-to localhost:8000/api/billing/webhook` prints a `whsec_`
to use as `STRIPE_WEBHOOK_SECRET`.

Plan state: the webhook maps Stripe's subscription status onto `subscription_status`
(active/trialing → `active`, past_due/unpaid → `past_due`, canceled → `canceled`); only
`active` (or an unexpired in-app trial) gets Premium. The success page also confirms the
session directly, so the plan switches even if the webhook is a few seconds behind.

## 5. Production configuration summary

| Setting | Local dev | Production |
|---|---|---|
| `RECRUIT_DATABASE_URL` | `postgresql://recruit_app:recruit_app@127.0.0.1:5432/recruit_dev` | Supabase **pooler** string |
| `RECRUIT_FRONTEND_ORIGIN` | `http://localhost:5173` | real Vercel URL(s), comma-separated |
| `RECRUIT_JWT_SECRET` | dev default OK (dev mode) | strong random value (enforced) |
| `RECRUIT_DEV_MODE` | `true` | unset / `false` |
| `VITE_API_BASE` (frontend) | unset (Vite proxy) | Railway backend URL |
| `STRIPE_SECRET_KEY` etc. | unset, or test keys | test keys for beta, live keys at launch |

## 6. Pre-launch checklist

- [ ] `RECRUIT_DEV_MODE` unset/false on Railway — confirm `/api/dev/outbox` returns 404
- [ ] `RECRUIT_JWT_SECRET` set to a fresh random value (boot fails otherwise — that's intentional)
- [ ] `backend/.env` never committed (`git log --all --full-history -- backend/.env` is empty)
      and no keys in the repo (`git grep re_` etc. comes back clean)
- [ ] `RECRUIT_FRONTEND_ORIGIN` = exact deployed frontend URL (scheme included, no trailing slash)
- [ ] `VITE_API_BASE` set on Vercel; log in on the deployed site and confirm the WebSocket
      connects (typing indicator in Messages is live) — proves CORS + WS wiring
- [ ] Railway volume mounted at `/app/uploads`
- [ ] Seed data absent in prod, or demo-account passwords changed
- [ ] Your own account promoted to `platform_admin`; admin dashboard reachable
- [ ] Signup page shows the beta data-use disclosure with your correct contact email
      (`BETA_CONTACT_EMAIL` in `frontend/src/pages/Signup.jsx`)
- [ ] Stripe keys, price ids and webhook secret set; one test-card upgrade flips the plan
- [ ] Send yourself a signup email end-to-end (Resend) or fetch the link from
      `/api/admin/outbox` and verify an account

## Known closed-beta limitations (accepted)

- Rate limiting and WebSocket fan-out are in-process: correct on Railway's single instance,
  **do not scale the service to multiple replicas** without moving both to Redis.
- The email outbox is in-memory (per-instance, cleared on restart).
- No Redis in prod: search caching falls back to in-memory per instance — fine at beta size.
