# PresentAI — Deployment Guide

Target architecture: **Vercel** (frontend) + **Google Cloud Run** (backend, Docker) + **Supabase** (already live) + **GitHub Actions** (CI). The backend Dockerfile is plain Docker with no Cloud-Run-specific tricks, so it's portable to any Docker host if you change your mind later.

All the config files below already exist in the repo. What's left is account-level setup only you can do (GitHub repo, Google Cloud project, Vercel project). Follow these steps in order.

---

## 1. Push to GitHub

This repo has no remote yet.

1. Create an empty repository on GitHub (no README/license/gitignore — this repo already has those).
2. From `presentai-v1/`:
   ```powershell
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```

CI (`.github/workflows/ci.yml`) runs automatically on every push/PR to `main`: lints + builds the frontend, and does an import smoke test on the backend. It has no effect on deployment — this is a separate, manual `gcloud` step (below), not wired to GitHub pushes.

## 2. Deploy the backend — Google Cloud Run

One-time setup:

1. Create a Google Cloud project (or reuse one) at [console.cloud.google.com](https://console.cloud.google.com). Billing must be enabled on the project for Cloud Run to work, even though you'll stay inside the always-free quota (2M requests/month, 360k GiB-seconds, 180k vCPU-seconds) at low traffic — Google requires a card on file, but won't charge unless you exceed it.
2. Install the [gcloud CLI](https://cloud.google.com/sdk/docs/install), then:
   ```powershell
   gcloud auth login
   gcloud config set project <your-project-id>
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com
   ```

Deploy (run from `presentai-v1/backend/`):

```powershell
gcloud run deploy presentai-backend `
  --source . `
  --region us-central1 `
  --allow-unauthenticated `
  --memory 512Mi `
  --cpu 1 `
  --min-instances 0 `
  --max-instances 3 `
  --set-env-vars "GROQ_API_KEY=...,SUPABASE_URL=...,SUPABASE_SERVICE_KEY=...,SUPABASE_ANON_KEY=...,CORS_ORIGINS=http://localhost:3000"
```

- `--source .` tells Cloud Build to build `backend/Dockerfile` for you — no local Docker build/push required, though you can build+push manually to Artifact Registry instead if you prefer.
- Fill in every key from `backend/.env.example` (copy real values from your local `backend/.env` — never commit that file). Leave `CORS_ORIGINS` as a placeholder for now; you'll update it in step 4 once you have a frontend URL.
- `--min-instances 0` means it scales to zero and cold-starts (a few seconds — the image is pure Python now, no ML runtime) after idle periods. That's what keeps it free; bump to `--min-instances 1` later if cold starts become annoying, but that moves you off the free tier.
- First deploy takes a couple of minutes. Cloud Run prints a service URL like `https://presentai-backend-xxxxxxxxxx-uc.a.run.app` — copy it.
- Sanity check: `curl https://<your-cloud-run-url>/health` → `{"status":"ok"}`.

To redeploy after code changes, rerun the same `gcloud run deploy` command from `backend/` (or wire up CI to do it automatically — see **Notes** below).

## 3. Deploy the frontend — Vercel

1. [vercel.com](https://vercel.com) → **Add New Project** → import this repo.
2. **Root Directory** → set to `frontend`. Vercel auto-detects Next.js.
3. **Environment Variables** → add the three keys from `frontend/.env.local.example`:
   - `NEXT_PUBLIC_API_URL` → your Cloud Run URL from step 2
   - `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY` → from your Supabase project settings
4. Deploy. Vercel gives you a URL like `https://<project>.vercel.app`.

## 4. Close the loop — CORS

Update the Cloud Run service's `CORS_ORIGINS` env var to your real Vercel URL:

```powershell
gcloud run services update presentai-backend `
  --region us-central1 `
  --update-env-vars "CORS_ORIGINS=https://<project>.vercel.app"
```

(comma-separated if you also want to allow a custom domain or Vercel preview URLs).

## 5. Smoke test

Open the Vercel URL, sign up, upload a small `.pptx`, run through to a report — same flow as `SETUP.md`'s local smoke test, on the live URLs.

---

## Notes

- **Vercel redeploys automatically** on every push to `main` once connected. **Cloud Run does not** — rerun `gcloud run deploy` (step 2) after backend changes, or set up auto-deploy: add a step to `.github/workflows/ci.yml`'s `backend` job using [`google-github-actions/deploy-cloudrun`](https://github.com/google-github-actions/deploy-cloudrun) with [Workload Identity Federation](https://github.com/google-github-actions/auth#setting-up-workload-identity-federation) (keyless — avoids storing a long-lived service account key as a GitHub secret). Not set up yet since it needs GCP-side IAM configuration only you can do.
- **Rotate leaked keys before going live.** Your local `backend/.env` and `frontend/.env.local` have never been committed (verified — `.env`/`.env.local` are gitignored), but since real keys have been visible in this working session's context, treat them as exposed and rotate the Supabase service key + any LLM provider keys you're not fully sure about before/after deploying.
- **No local ML dependencies.** Persona-instruction filtering uses a regex blocklist (`backend/app/services/filter.py`) instead of a BERT model — this keeps the image pure-Python, small, and fast to cold-start, which matters on a scale-to-zero free tier.
- **Env vars set via `--set-env-vars` are visible in `gcloud run services describe`** (not encrypted secrets). For anything you'd rather not have sitting in plaintext service config, use [Secret Manager](https://cloud.google.com/run/docs/configuring/services/secrets) and reference it with `--set-secrets` instead.
- **No automated test suite exists yet.** CI's backend job is an import smoke test only, not a correctness check. If you want real test coverage before/after deploying, that's a separate piece of work.
