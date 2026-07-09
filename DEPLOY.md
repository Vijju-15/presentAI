# PresentAI — Deployment Guide

Target architecture: **Vercel** (frontend) + **Railway** (backend, Docker) + **Supabase** (already live) + **GitHub Actions** (CI). This is the only supported path — the app isn't containerized for anything else, though the backend Dockerfile is portable to any Docker host if you change your mind later.

All the config files below already exist in the repo. What's left is account-level setup only you can do (GitHub repo, Vercel project, Railway project). Follow these steps in order.

---

## 1. Push to GitHub

This repo has no remote yet.

1. Create an empty repository on GitHub (no README/license/gitignore — this repo already has those).
2. From `presentai-v1/`:
   ```powershell
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```

CI (`.github/workflows/ci.yml`) runs automatically on every push/PR to `main`: lints + builds the frontend, and does an import smoke test on the backend. It has no effect on deployment — Vercel and Railway deploy independently via their own GitHub integrations (steps 2–3).

## 2. Deploy the backend — Railway

1. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo** → select this repo.
2. Project **Settings** → **Root Directory** → set to `backend`. Railway will auto-detect `backend/Dockerfile` and `backend/railway.json` (health check at `/health`).
3. **Variables** tab → add every key from `backend/.env.example`, using your real values (copy them straight from your local `backend/.env` — never commit that file). At minimum: `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`. Leave `CORS_ORIGINS` for now — you'll set it in step 4 once you have a frontend URL.
4. Deploy. First build takes several minutes (downloads torch + pre-caches the Detoxify model). Once live, Railway gives you a public URL like `https://<service>.up.railway.app` — copy it.
5. Sanity check: `curl https://<your-railway-url>/health` → `{"status":"ok"}`.

## 3. Deploy the frontend — Vercel

1. [vercel.com](https://vercel.com) → **Add New Project** → import this repo.
2. **Root Directory** → set to `frontend`. Vercel auto-detects Next.js.
3. **Environment Variables** → add the three keys from `frontend/.env.local.example`:
   - `NEXT_PUBLIC_API_URL` → your Railway URL from step 2.4
   - `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY` → from your Supabase project settings
4. Deploy. Vercel gives you a URL like `https://<project>.vercel.app`.

## 4. Close the loop — CORS

Go back to Railway → **Variables** → set:
```
CORS_ORIGINS=https://<project>.vercel.app
```
(comma-separated if you also want to allow a custom domain or Vercel preview URLs). Redeploy the backend for it to take effect.

## 5. Smoke test

Open the Vercel URL, sign up, upload a small `.pptx`, run through to a report — same flow as `SETUP.md`'s local smoke test, on the live URLs.

---

## Notes

- **Redeploys are automatic.** Both Vercel and Railway redeploy on every push to `main` once connected — no CI step pushes anything.
- **Rotate leaked keys before going live.** Your local `backend/.env` and `frontend/.env.local` have never been committed (verified — `.env`/`.env.local` are gitignored), but since real keys have been visible in this working session's context, treat them as exposed and rotate the Supabase service key + any LLM provider keys you're not fully sure about before/after deploying.
- **Detoxify/torch make the backend image large (~2-3 GB) and the build slow (~5-10 min).** This is expected — CPU-only torch is already used to keep it as small as possible.
- **No automated test suite exists yet.** CI's backend job is an import smoke test only, not a correctness check. If you want real test coverage before/after deploying, that's a separate piece of work.
