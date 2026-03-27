# Deployment Guide — ACM Certificate System

## Free Stack Overview

| Layer    | Platform                                 | Free Tier Limits                        |
|----------|------------------------------------------|-----------------------------------------|
| Frontend | [Vercel](https://vercel.com)             | Unlimited deploys, global CDN           |
| Backend  | [Render](https://render.com)             | 1 web service; sleeps after 15 min idle |
| Database | [Supabase](https://supabase.com) Postgres| 500 MB DB, 1 GB storage                 |
| Email    | [Resend](https://resend.com)             | 3 000 emails/month, 100/day             |

> **Cold-start note:** Render free tier sleeps after 15 min of inactivity. The first request after sleeping takes ~30 s. Upgrade to $7/mo to keep it always-on.

---

## Pre-deployment Checklist

Before you start, have the following ready:

- [ ] GitHub repo with the project pushed
- [ ] Supabase project (already set up — you have DB URL + storage keys)
- [ ] Render account at render.com (sign in with GitHub)
- [ ] Vercel account at vercel.com (sign in with GitHub)
- [ ] Resend account at resend.com + an API key

---

## Step 1 — Supabase: Create Storage Bucket

Your database and API keys are already set up. You only need to create the storage bucket the app uploads certificate PNGs to.

1. Open your Supabase project → **Storage → New bucket**
2. Name it exactly: **`certificate-images`**
3. Set it to **Public** so certificate image URLs are directly accessible
4. Click **Save**

> The backend `storage.py` uploads all generated certificate PNGs here. The bucket name must match exactly.

---

## Step 2 — Resend: Get API Key

1. Go to [resend.com](https://resend.com) → **Dashboard → API Keys → Create API Key**
2. Name it `acm-certificate-production`, permission = **Sending access**
3. Copy the key (starts with `re_`)

**No custom domain needed** — use `onboarding@resend.dev` as the sender for testing. Resend will only deliver to your own verified Resend account email in this mode. When ready to send to all participants, add a domain in Resend → Domains and update `EMAIL_FROM`.

---

## Step 3 — Deploy Backend to Render

**Option A — Blueprint (recommended, one click using `render.yaml`):**

1. Go to [render.com](https://render.com) → **New → Blueprint**
2. Connect your GitHub repo — Render will auto-read `render.yaml` from the repo root
3. Fill in the prompted secret values (see table below)
4. Click **Apply**

**Option B — Manual:**

1. **New → Web Service** → connect your GitHub repo
2. Set:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Plan:** Free

Add these **Environment Variables** in the Render dashboard:

| Key                         | Value                                                  | Notes                                           |
|----------------------------|--------------------------------------------------------|-------------------------------------------------|
| `DATABASE_URL`              | `postgresql://postgres.xxx:...@aws-...supabase.com/postgres` | Supabase → Settings → Database → Connection URI |
| `SECRET_KEY`                | *(click Generate)*                                     | Must be long and random — keep secret           |
| `ALGORITHM`                 | `HS256`                                                |                                                 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30`                                                 |                                                 |
| `ADMIN_EMAIL`               | your admin email                                       | Seeded on first boot                            |
| `ADMIN_PASSWORD`            | strong password                                        | Must be unique and high-entropy                 |
| `CORS_ORIGINS`              | `["https://your-app.vercel.app"]`                      | Never use wildcard origins in production         |
| `SUPABASE_URL`              | `https://xxx.supabase.co`                              | Supabase → Settings → API → Project URL         |
| `SUPABASE_SERVICE_KEY`      | `sb_secret_...`                                        | Supabase → Settings → API → service_role key    |
| `ENV`                       | `production`                                           |                                                 |
| `APP_NAME`                  | `ACM Certificate System`                               |                                                 |
| `EMAIL_PROVIDER`            | `resend`                                               | Render blocks SMTP; Resend uses HTTPS           |
| `RESEND_API_KEY`            | `re_xxxxx`                                             | From Step 2                                     |
| `EMAIL_FROM`                | `onboarding@resend.dev`                                | No domain needed for testing                    |
| `FRONTEND_VERIFY_URL`       | `https://your-app.vercel.app/verify`                   | Fill in after Step 4                            |

5. Click **Deploy** — monitor the build log
6. Once live, test the health endpoint:
   ```
   https://acm-certificate-backend.onrender.com/health
   ```
   Expected response: `{"status":"healthy","app":"ACM Certificate System"}`

---

## Step 4 — Deploy Frontend to Vercel

1. Go to [vercel.com](https://vercel.com) → **Add New Project**
2. Import your GitHub repo
3. Set **Root Directory** to `frontend`
4. Under **Environment Variables**, add:

   | Key           | Value                                            |
   |---------------|--------------------------------------------------|
   | `VITE_API_URL` | `https://acm-certificate-backend.onrender.com`  |

5. Click **Deploy**
6. Copy your Vercel URL — e.g. `https://acm-certificates.vercel.app`

---

## Step 5 — Wire Frontend URL Back into Backend

Now that you have the Vercel URL, update two Render env vars:

| Key                   | New Value                                      |
|-----------------------|------------------------------------------------|
| `CORS_ORIGINS`        | `["https://acm-certificates.vercel.app"]`      |
| `FRONTEND_VERIFY_URL` | `https://acm-certificates.vercel.app/verify`   |

Then: **Render → Manual Deploy → Deploy latest commit**

---

## Step 6 — Smoke Test All Flows

Open your Vercel URL and go through every flow:

### Auth
- [ ] Go to `/admin/login` — log in with your `ADMIN_EMAIL` / `ADMIN_PASSWORD`
- [ ] Confirm redirect to admin dashboard (JWT issued successfully)

### Workshops
- [ ] Create a workshop via the admin UI
- [ ] Verify it appears on the public workshop list

### Certificate Templates
- [ ] Upload a template image for a workshop
- [ ] Set name/code position and save the template

### Certificate Generation
- [ ] Add participants to a workshop (CSV or manual)
- [ ] Click **Generate Certificates**
- [ ] Confirm status changes to `GENERATED`
- [ ] Download a single certificate image
- [ ] Download the ZIP of all certificates for the workshop

### Certificate Verification (Public)
- [ ] Go to `https://your-app.vercel.app/verify`
- [ ] Enter a valid certificate code
- [ ] Confirm certificate details are displayed correctly

### Email
- [ ] Send a certificate email from the admin UI
- [ ] Check Resend Dashboard → **Logs** for delivery confirmation
- [ ] Check the verification link in the email resolves correctly

### API Docs
- [ ] Open `https://acm-certificate-backend.onrender.com/docs`
- [ ] All routes (auth, certificates, workshops, templates, images) should be visible

---

## Local Development

```bash
# Backend
cd backend
cp .env.example .env      # fill in your real Supabase + Resend values
pip install -r requirements.txt
uvicorn main:app --reload
# → http://localhost:8000
# → http://localhost:8000/docs

# Frontend (new terminal)
cd frontend
cp .env.example .env      # VITE_API_URL=http://localhost:8000
npm install
npm run dev
# → http://localhost:5173
```

Seed the database with sample workshops and create the admin account:
```bash
cd backend
python init_db.py
```

---

## Environment Variables Reference

### Backend (`backend/.env`)

| Variable                     | Required | Description                                          |
|-----------------------------|----------|------------------------------------------------------|
| `DATABASE_URL`               | ✅       | Supabase Postgres connection URI                      |
| `SECRET_KEY`                 | ✅       | JWT signing key — keep secret, min 32 chars           |
| `ALGORITHM`                  | ✅       | `HS256`                                              |
| `ACCESS_TOKEN_EXPIRE_MINUTES`| ✅       | Token TTL in minutes (`30`)                          |
| `ADMIN_EMAIL`                | ✅       | Seeded admin email on first boot                     |
| `ADMIN_PASSWORD`             | ✅       | Seeded admin password — change from default          |
| `CORS_ORIGINS`               | ✅       | JSON array of allowed frontend origins               |
| `SUPABASE_URL`               | ✅       | Supabase project URL                                 |
| `SUPABASE_SERVICE_KEY`       | ✅       | Supabase service_role key (not the anon key)          |
| `ENV`                        | ✅       | `production` or `development`                        |
| `APP_NAME`                   | ✅       | Display name                                         |
| `EMAIL_PROVIDER`             | ✅       | `resend` (production) or `smtp` (local dev)           |
| `RESEND_API_KEY`             | ✅*      | Required when `EMAIL_PROVIDER=resend`                |
| `EMAIL_FROM`                 | ✅       | `onboarding@resend.dev` for testing; verified address for production |
| `FRONTEND_VERIFY_URL`        | ✅       | Base URL for certificate verify links in emails      |

### Frontend (`frontend/.env`)

| Variable       | Required | Description                                |
|----------------|----------|--------------------------------------------|
| `VITE_API_URL` | ✅       | Backend base URL, no trailing slash         |

---

## Upgrading Email to a Real Domain

When ready to send to all participants (not just your own Resend email):

1. Resend → **Domains → Add Domain** (e.g. `yourdomain.com`)
2. Add the DNS records Resend shows — usually verified in < 5 min
3. Update `EMAIL_FROM` in Render to `noreply@yourdomain.com`
4. Redeploy backend

---

## Troubleshooting

| Symptom                          | Likely Cause                         | Fix                                                         |
|----------------------------------|--------------------------------------|-------------------------------------------------------------|
| Frontend shows CORS error        | `CORS_ORIGINS` missing Vercel URL    | Update in Render env vars → redeploy                        |
| `/health` returns 502            | Service sleeping or still building   | Wait ~30 s, retry; check Render build logs                  |
| Certificate PNGs not uploading   | Supabase bucket missing or wrong name | Create `certificate-images` bucket in Supabase Storage      |
| Emails not sending               | `RESEND_API_KEY` not set             | Add key in Render env vars → redeploy                       |
| Login fails on production        | Wrong admin credentials in env vars  | Check `ADMIN_EMAIL`/`ADMIN_PASSWORD` in Render match login  |
| Admin account not created        | DB unreachable during startup        | Verify `DATABASE_URL` is correct and Supabase is running    |
| Verify page shows "not found"    | `FRONTEND_VERIFY_URL` wrong          | Update to `https://your-app.vercel.app/verify` in Render    |
