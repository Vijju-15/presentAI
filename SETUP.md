# PresentAI V1 — Setup Checklist

Run these once before you start the app. Order matters.

## 1. Supabase database schema

Buckets `presentations`, `audio`, `slide-images` are already created in your project.

The schema (tables, RLS, signup trigger) is **not yet applied**. Apply it now:

1. Open Supabase Dashboard → SQL Editor → **+ New query**
2. Open `supabase_schema.sql` in this folder
3. Copy the entire file, paste into the editor, click **Run**
4. Expect: `Success. No rows returned.` — that means every `CREATE` succeeded
5. Verify: Dashboard → Table Editor — you should see 9 tables: `profiles`, `sessions`, `slides`, `presentation_briefs`, `persona_configs`, `recordings`, `slide_transcripts`, `evaluations`, `recommendations`

If you re-run it later, all statements are idempotent — safe to re-execute.

## 2. Backend conda environment

Already created as `presentai` (Python 3.11) with every dep installed. To re-create from scratch if you ever blow it away:

```powershell
conda create -n presentai python=3.11 -y
conda activate presentai
pip install -r backend\requirements.txt
```

PPTX slide-image rendering (`app/services/render.py`) shells out to LibreOffice (`soffice`) — same as the deployed Dockerfile — rather than driving Windows PowerPoint via COM. Install [LibreOffice](https://www.libreoffice.org/download/download/) locally and make sure `soffice` is on `PATH`, or slide uploads will still work but fall back to text-only (no rendered images) in local dev.

## 3. Frontend dependencies

```powershell
cd frontend
npm install
```

## 4. Running the app

In two terminals:

**Terminal A — backend (port 8000):**
```powershell
cd backend
.\run_backend.ps1
```

**Terminal B — frontend (port 3000):**
```powershell
cd frontend
npm run dev
```

Open http://localhost:3000.

## 5. First-run smoke test

1. Sign up at `/auth` with any email + password (Supabase sends a confirmation email — for local dev, disable email confirmation in Supabase Dashboard → Authentication → Providers → Email)
2. From dashboard, click **New Session**
3. Upload a small `.pptx` (3-5 slides)
4. Select all 3 personas, leave instructions blank, **Confirm**
5. Click **Start Presentation**, narrate each slide, click **Next Slide**, finally **Finish**
6. Wait through the processing stepper (~20-40s)
7. Confirm the report page shows the radar charts, accordion, panel verdict, and recommendations

## Common issues

- **`model_decommissioned` from Groq** — verify `backend\.env` has `GROQ_LLM_MODEL=llama-3.3-70b-versatile`.
- **Mic permission denied in Chrome** — site settings → microphone → allow for `localhost`.
- **RLS error inserting rows from backend** — backend uses `SUPABASE_SERVICE_KEY` which bypasses RLS. If you see RLS errors, the wrong key is in `.env`.
