# Deployment Guide

## Recommended Free Stack

| Layer     | Platform                                  | Notes                                        |
|-----------|-------------------------------------------|----------------------------------------------|
| Frontend  | [Vercel](https://vercel.com)              | Free, CDN-backed, auto-deploys from GitHub   |
| Backend   | [Render](https://render.com)              | Free web service (cold starts after inactivity) |
| Database  | [Supabase](https://supabase.com) Postgres | You already use Supabase — use the same project |

---

## Prerequisites

- GitHub repository with this project pushed
- [Supabase](https://supabase.com) project created (for both DB and storage)
- Accounts on [Render](https://render.com) and [Vercel](https://vercel.com) (sign in with GitHub)

---

## Step 1 — Supabase (Database & Storage)

1. Go to your Supabase project → **Project Settings → Database → Connection string → URI**
2. Copy the `postgresql://...` URI — this is your `DATABASE_URL`
3. Go to **Project Settings → API** and copy:
   - **Project URL** → `SUPABASE_URL`
   - **service_role** key → `SUPABASE_SERVICE_KEY`
4. In **Storage**, create a bucket named `certificates` (set to private or public as preferred)

---

## Step 2 — Deploy Backend to Render

1. Go to [render.com](https://render.com) → **New → Web Service**
2. Connect your GitHub repo
3. Configure:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Plan:** Free
4. Add these **Environment Variables** (Dashboard → Environment):

   | Key | Value |
   |-----|-------|
   | `DATABASE_URL` | Your Supabase Postgres URI |
   | `SECRET_KEY` | A long random string (use Render's "Generate" button) |
   | `ADMIN_EMAIL` | Your admin email |
   | `ADMIN_PASSWORD` | A strong password |
   | `CORS_ORIGINS` | `["https://your-app.vercel.app"]` (fill in after Step 3) |
   | `SUPABASE_URL` | Your Supabase project URL |
   | `SUPABASE_SERVICE_KEY` | Your Supabase service role key |
   | `ENV` | `production` |
   | `FRONTEND_VERIFY_URL` | `https://your-app.vercel.app/verify` |

5. Click **Deploy**. Note the URL: `https://acm-certificate-backend.onrender.com`

> **Tip:** You can also use `render.yaml` at the repo root — Render will auto-detect it via **New → Blueprint**.

---

## Step 3 — Deploy Frontend to Vercel

1. Go to [vercel.com](https://vercel.com) → **Add New Project**
2. Import your GitHub repo
3. Set **Root Directory** to `frontend`
4. Add **Environment Variable**:

   | Key | Value |
   |-----|-------|
   | `VITE_API_URL` | `https://acm-certificate-backend.onrender.com` |

5. Click **Deploy**. Note the URL: `https://your-app.vercel.app`

6. Go back to **Render** and update `CORS_ORIGINS` and `FRONTEND_VERIFY_URL` with the Vercel URL, then **Manual Deploy → Deploy latest commit**.

---

## Step 4 — Verify

- Frontend: `https://your-app.vercel.app`
- Backend health check: `https://acm-certificate-backend.onrender.com/health`
- API docs: `https://acm-certificate-backend.onrender.com/docs`

---

## Local Development

```bash
# Backend
cd backend
cp .env.example .env   # fill in values
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend
cd frontend
cp .env.example .env   # set VITE_API_URL=http://localhost:8000
npm install
npm run dev
```

---

## Notes

- **Render free tier** spins down after 15 minutes of inactivity — first request after idle takes ~30 seconds to cold-start. Upgrade to a paid plan ($7/mo) to avoid this.
- **Supabase free tier** allows 500 MB database and 1 GB storage.
- **Vercel free tier** has no practical limits for a project this size.
- Generated certificate images are stored in Supabase Storage, so they persist across Render redeploys.
