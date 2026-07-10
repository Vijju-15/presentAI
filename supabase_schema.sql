-- ============================================================
-- PresentAI V1 — Supabase Database Schema
-- Paste this entire file into Supabase Dashboard > SQL Editor > New Query > Run
-- Idempotent: safe to re-run (uses IF NOT EXISTS / OR REPLACE).
-- ============================================================

-- ── Table: profiles ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS profiles (
  id           UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email        TEXT NOT NULL,
  full_name    TEXT,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);

-- Auto-create profile on signup
--
-- SET search_path = '' + fully-qualified public.profiles: without this,
-- Postgres resolves the unqualified "profiles" using the CALLING session's
-- search_path, not the function owner's. supabase_auth_admin (the role
-- GoTrue uses to fire this trigger) has search_path=auth (no "public"), so
-- an unqualified reference fails signup entirely with "relation profiles
-- does not exist" -> surfaced to the client as "Database error saving new
-- user". Pinning search_path also closes the usual SECURITY DEFINER
-- search-path-injection risk.
CREATE OR REPLACE FUNCTION handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
  INSERT INTO public.profiles (id, email)
  VALUES (NEW.id, NEW.email)
  ON CONFLICT (id) DO NOTHING;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = '';

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW EXECUTE FUNCTION handle_new_user();

-- ── Table: sessions ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sessions (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id            UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title              TEXT NOT NULL,
  file_url           TEXT,
  file_type          TEXT CHECK (file_type IN ('pptx','pdf')),
  slide_count        INTEGER,
  personas_selected  TEXT[] NOT NULL DEFAULT '{}',
  status             TEXT DEFAULT 'uploading'
                     CHECK (status IN ('uploading','parsing','selecting',
                            'briefing','presenting','transcribing',
                            'evaluating','complete','error')),
  created_at         TIMESTAMPTZ DEFAULT NOW(),
  completed_at       TIMESTAMPTZ
);

-- Supports the daily session-creation limit check (GET /limit-status and the
-- POST / limit check in app/api/sessions.py both filter by user_id + created_at).
CREATE INDEX IF NOT EXISTS idx_sessions_user_created ON sessions(user_id, created_at);

-- ── Table: slides ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS slides (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  slide_number  INTEGER NOT NULL,
  title         TEXT,
  content       JSONB NOT NULL DEFAULT '[]',
  image_url     TEXT,   -- reserved for V2 slide-image rendering
  created_at    TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (session_id, slide_number)
);

-- ── Table: presentation_briefs ────────────────────────────────
CREATE TABLE IF NOT EXISTS presentation_briefs (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id   UUID NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,
  brief_text   TEXT NOT NULL,
  token_count  INTEGER,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);

-- ── Table: persona_configs ────────────────────────────────────
CREATE TABLE IF NOT EXISTS persona_configs (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id          UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  persona             TEXT NOT NULL CHECK (persona IN ('hod','class_teacher','subject_teacher')),
  custom_instruction  TEXT,
  toxicity_score      FLOAT,
  was_filtered        BOOLEAN DEFAULT FALSE,
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (session_id, persona)
);

-- ── Table: recordings ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS recordings (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id       UUID NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,
  audio_url        TEXT,
  slide_time_log   JSONB NOT NULL DEFAULT '[]',
  full_transcript  TEXT,
  transcript_words JSONB,
  duration_seconds FLOAT,
  created_at       TIMESTAMPTZ DEFAULT NOW()
);

-- ── Table: slide_transcripts ──────────────────────────────────
CREATE TABLE IF NOT EXISTS slide_transcripts (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id       UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  slide_id         UUID NOT NULL REFERENCES slides(id) ON DELETE CASCADE,
  slide_number     INTEGER NOT NULL,
  transcript_text  TEXT NOT NULL,
  word_count       INTEGER,
  duration_seconds FLOAT,
  created_at       TIMESTAMPTZ DEFAULT NOW()
);

-- ── Table: evaluations ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS evaluations (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  persona       TEXT NOT NULL CHECK (persona IN ('hod','class_teacher','subject_teacher','panel')),
  report        JSONB NOT NULL,
  token_used    INTEGER,
  created_at    TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (session_id, persona)
);

-- ── Table: recommendations ────────────────────────────────────
CREATE TABLE IF NOT EXISTS recommendations (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id   UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  slide_id     UUID NOT NULL REFERENCES slides(id) ON DELETE CASCADE,
  slide_number INTEGER NOT NULL,
  annotations  JSONB NOT NULL DEFAULT '[]',
  created_at   TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (session_id, slide_id)
);

-- ── Table: viva_questions ─────────────────────────────────────
-- Likely viva/examiner questions generated per evaluator persona, each with a
-- model answer + "what it tests" note. One row per (session, persona).
CREATE TABLE IF NOT EXISTS viva_questions (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id   UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  persona      TEXT NOT NULL,
  questions    JSONB NOT NULL DEFAULT '[]',
  created_at   TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (session_id, persona)
);

-- ── Table: feedback ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS feedback (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  name       TEXT NOT NULL,
  email      TEXT NOT NULL,
  rating     INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  message    TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- Row Level Security
-- ============================================================
ALTER TABLE profiles            ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions            ENABLE ROW LEVEL SECURITY;
ALTER TABLE slides              ENABLE ROW LEVEL SECURITY;
ALTER TABLE presentation_briefs ENABLE ROW LEVEL SECURITY;
ALTER TABLE persona_configs     ENABLE ROW LEVEL SECURITY;
ALTER TABLE recordings          ENABLE ROW LEVEL SECURITY;
ALTER TABLE slide_transcripts   ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluations         ENABLE ROW LEVEL SECURITY;
ALTER TABLE recommendations     ENABLE ROW LEVEL SECURITY;
ALTER TABLE viva_questions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback            ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "profiles_own" ON profiles;
CREATE POLICY "profiles_own" ON profiles
  FOR ALL USING (id = auth.uid());

DROP POLICY IF EXISTS "sessions_own" ON sessions;
CREATE POLICY "sessions_own" ON sessions
  FOR ALL USING (user_id = auth.uid());

DROP POLICY IF EXISTS "slides_via_session" ON slides;
CREATE POLICY "slides_via_session" ON slides
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "briefs_via_session" ON presentation_briefs;
CREATE POLICY "briefs_via_session" ON presentation_briefs
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "persona_configs_via_session" ON persona_configs;
CREATE POLICY "persona_configs_via_session" ON persona_configs
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "recordings_via_session" ON recordings;
CREATE POLICY "recordings_via_session" ON recordings
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "transcripts_via_session" ON slide_transcripts;
CREATE POLICY "transcripts_via_session" ON slide_transcripts
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "evaluations_via_session" ON evaluations;
CREATE POLICY "evaluations_via_session" ON evaluations
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "recommendations_via_session" ON recommendations;
CREATE POLICY "recommendations_via_session" ON recommendations
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "viva_via_session" ON viva_questions;
CREATE POLICY "viva_via_session" ON viva_questions
  FOR ALL USING (session_id IN (SELECT id FROM sessions WHERE user_id = auth.uid()));

DROP POLICY IF EXISTS "feedback_own" ON feedback;
CREATE POLICY "feedback_own" ON feedback
  FOR ALL USING (user_id = auth.uid());
