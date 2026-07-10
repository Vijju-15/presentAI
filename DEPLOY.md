# PresentAI — Deployment Guide

Target architecture: **Vercel** (frontend) + **Render** (backend, Docker) + **Supabase** (already live) + **GitHub Actions** (CI). The backend Dockerfile is plain Docker with no Render-specific tricks, so it's portable to any Docker host if you change your mind later.

(We tried Google Cloud Run first, but GCP required a prepaid billing balance before it would deploy anything, even within the free quota — not worth it for a personal project. Render's free web service tier needs no card at all.)

All the config files below already exist in the repo. What's left is account-level setup only you can do (GitHub repo, Render project, Vercel project). Follow these steps in order.

---

## 1. Push to GitHub

Already done — this repo is connected to a GitHub remote and pushed.

CI (`.github/workflows/ci.yml`) runs automatically on every push/PR to `main`: lints + builds the frontend, and does an import smoke test on the backend. It has no effect on deployment — Vercel and Render deploy independently via their own GitHub integrations (steps 2–3).

## 2. Deploy the backend — Render

1. [render.com](https://render.com) → sign up (GitHub login is easiest) → **New** → **Web Service**.
2. Connect this GitHub repo.
3. **Root Directory** → `backend`. Render will detect `backend/Dockerfile` automatically — set **Runtime** to **Docker** if it doesn't.
4. **Instance Type** → **Free**.
5. **Health Check Path** → `/health`.
6. **Environment Variables** → add every key from `backend/.env.example`, using real values (copy them from your local `backend/.env` — never commit that file). At minimum: `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`. Leave `CORS_ORIGINS` as a placeholder for now — you'll set it in step 4 once you have a frontend URL.
7. **Create Web Service**. First build takes a couple of minutes (no ML dependencies to download — the image is pure Python). Render gives you a public URL like `https://presentai-backend.onrender.com` — copy it.
8. Sanity check: `curl https://<your-render-url>/health` → `{"status":"ok"}`.

## 3. Deploy the frontend — Vercel

1. [vercel.com](https://vercel.com) → **Add New Project** → import this repo.
2. **Root Directory** → set to `frontend`. Vercel auto-detects Next.js.
3. **Environment Variables** → add the three keys from `frontend/.env.local.example`:
   - `NEXT_PUBLIC_API_URL` → your Render URL from step 2.7
   - `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY` → from your Supabase project settings
4. Deploy. Vercel gives you a URL like `https://<project>.vercel.app`.

## 4. Close the loop — CORS

Go back to Render → your service → **Environment** → set:
```
CORS_ORIGINS=https://<project>.vercel.app
```
(comma-separated if you also want to allow a custom domain or Vercel preview URLs). Render redeploys automatically when you save an env var change.

## 5. Smoke test

Open the Vercel URL, sign up, upload a small `.pptx`, run through to a report — same flow as `SETUP.md`'s local smoke test, on the live URLs.

---

## Notes

- **Redeploys are automatic.** Both Vercel and Render redeploy on every push to `main` once connected — no CI step pushes anything.
- **Free-tier cold starts.** Render's free web service spins down after 15 minutes of inactivity; the next request wakes it up, which takes roughly 30-50 seconds. Fine for a demo/personal project — if it becomes annoying, Render's paid tier ($7/mo) removes it, or you could ping `/health` on a schedule to keep it warm (a form of misuse of the free tier, use judgment).
- **Rotate leaked keys before going live.** Your local `backend/.env` and `frontend/.env.local` have never been committed (verified — `.env`/`.env.local` are gitignored), but since real keys have been visible in this working session's context, treat them as exposed and rotate the Supabase service key + any LLM provider keys you're not fully sure about before/after deploying.
- **No local ML dependencies.** Persona-instruction filtering uses a regex blocklist (`backend/app/services/filter.py`) instead of a BERT model — this keeps the image pure-Python, small, and fast, which matters for cold starts on a free tier.
- **No automated test suite exists yet.** CI's backend job is an import smoke test only, not a correctness check. If you want real test coverage before/after deploying, that's a separate piece of work.
