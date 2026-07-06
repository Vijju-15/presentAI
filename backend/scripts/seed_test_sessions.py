"""
scripts/seed_test_sessions.py
-----------------------------
Dev/test utility — NOT part of the app runtime.

Seeds the database with several "test sessions" for one presentation deck, each
representing a different student speaking style, so the whole evaluation pipeline
can be exercised in the UI without recording any audio.

For each profile it:
  1. generates per-slide narration in that style with the LLM (saved to
     scripts/test_transcripts/<key>.json for review/re-use),
  2. inserts the same DB rows the real upload/record flow would (slides, brief,
     persona_configs, slide_transcripts, recordings) — skipping audio/Whisper,
  3. runs the real evaluation pipeline (_run_full_pipeline) to produce persona
     evaluations + panel verdict + viva questions,
  4. labels the session "TEST · <profile>" so the cases are easy to tell apart.

Re-runnable: on each run it first deletes only this user's prior "TEST · …"
sessions (cascades to children); real sessions are never touched.

Usage (from the backend/ dir, with the presentai conda env):
    & "<conda>\\python.exe" scripts/seed_test_sessions.py
"""

import os
import sys
import json
import asyncio
from pathlib import Path

# ── Bootstrap: run as if from backend/ so config + templates resolve ──────────
BACKEND_DIR = Path(__file__).resolve().parents[1]          # .../presentai-v1/backend
os.chdir(BACKEND_DIR)
sys.path.insert(0, str(BACKEND_DIR))

# Windows consoles default to cp1252 and choke on non-ASCII in print(); force UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from dotenv import load_dotenv  # noqa: E402
load_dotenv(BACKEND_DIR / ".env")

import litellm  # noqa: E402
litellm.set_verbose = False

from app.core.supabase_client import get_admin_client          # noqa: E402
from app.services.parser import parse_pptx                      # noqa: E402
from app.services.brief import generate_brief                   # noqa: E402
from app.llm.model_access import model_registry                 # noqa: E402
from app.llm.guardrails import parse_json_loose                 # noqa: E402
from app.api.evaluation import _run_full_pipeline               # noqa: E402

# ── Config ────────────────────────────────────────────────────────────────────
USER_EMAIL = "pavanr4042@gmail.com"
PPTX_PATH = BACKEND_DIR.parents[1] / "Agentic_AI_Seminar.pptx"  # c:\AI presentation Evaluator\...
PERSONAS = ["hod", "class_teacher", "subject_teacher"]
TITLE_PREFIX = "TEST · "
TRANSCRIPT_DIR = BACKEND_DIR / "scripts" / "test_transcripts"

# Each profile: a speaking style the LLM must WRITE in-character, plus a
# simulated words-per-minute used to derive per-slide duration_seconds.
PROFILES = [
    {
        "key": "confident_expert",
        "label": "Confident + Expert",
        "wpm": 145,
        "style": (
            "A confident, well-prepared student who deeply understands the topic. "
            "Speak fluently and precisely with clear structure (First... Next... "
            "Therefore...). Add accurate technical depth and a concrete example or "
            "implication on each slide. No filler, no hedging. 3-5 sentences per slide."
        ),
    },
    {
        "key": "underconfident_expert",
        "label": "Underconfident + Expert",
        "wpm": 120,
        "style": (
            "You know the material well and your facts are correct, but you are "
            "nervous and unsure of yourself. Hedge constantly ('um', 'I think', "
            "'maybe', \"I'm not totally sure but\", 'sort of', 'I guess'), and trail "
            "off sometimes. Content accurate, delivery timid. 3-5 sentences per slide."
        ),
    },
    {
        "key": "fluent_shallow",
        "label": "Fluent but Shallow",
        "wpm": 150,
        "style": (
            "A smooth, confident speaker whose understanding is only surface-level. "
            "Speak clearly and engagingly but stay generic and high-level: define "
            "terms loosely, avoid specifics, gloss over details with 'and so on'. "
            "No real depth. 2-4 sentences per slide."
        ),
    },
    {
        "key": "weak_all",
        "label": "Weak (grammar + no knowledge)",
        "wpm": 110,
        "style": (
            "You barely understand the topic and your English is weak. Use broken "
            "grammar, wrong word choices, heavy filler ('uh', 'like', 'basically', "
            "'you know'), incomplete sentences, and frequently go off-topic or say "
            "vague/incorrect things. Often just restate the slide title vaguely. "
            "2-3 short, messy sentences per slide."
        ),
    },
    {
        "key": "fast_rusher",
        "label": "Fast Rusher",
        "wpm": 210,
        "style": (
            "You know the content but you are rushing to finish on time. Cram many "
            "points into long run-on sentences with minimal pauses, jumping quickly "
            "between ideas. Accurate but breathless and dense. 3-5 packed sentences per slide."
        ),
    },
    {
        "key": "slow_rambler",
        "label": "Slow Rambler",
        "wpm": 95,
        "style": (
            "You speak slowly and pad heavily. Ramble, repeat yourself, add tangents "
            "and filler ('so basically what I'm trying to say is...'), and take a long "
            "time to make simple points. Medium accuracy but you lose the thread. "
            "4-6 meandering sentences per slide."
        ),
    },
    {
        "key": "slide_reader",
        "label": "Slide Reader",
        "wpm": 130,
        "style": (
            "You simply read the slide's bullet points aloud almost verbatim, adding "
            "little or nothing of your own. Monotone, no elaboration, no examples. "
            "1-2 sentences per slide that essentially restate the bullets."
        ),
    },
    {
        "key": "overconfident_wrong",
        "label": "Overconfident but Wrong",
        "wpm": 160,
        "style": (
            "You sound extremely confident and assertive, but you frequently state "
            "incorrect facts, make up definitions, and misattribute concepts -- all "
            "delivered as if absolutely certain. Strong delivery, wrong content. "
            "3-5 confident but factually flawed sentences per slide."
        ),
    },
]


def _deck_text(slides: list[dict]) -> str:
    lines: list[str] = []
    for s in slides:
        lines.append(f"[Slide {s['slide_number']}] {s.get('title') or ''}".rstrip())
        for b in s.get("content") or []:
            lines.append(f"  - {b}")
        if not (s.get("content") or []):
            lines.append("  - (no bullet text)")
    return "\n".join(lines)


async def generate_transcript(profile: dict, slides: list[dict]) -> dict[int, str]:
    """Returns {slide_number: narration} written in the profile's style (LLM)."""
    model = model_registry.get_model("brief")
    provider_kwargs = model_registry.get_provider_kwargs(model)
    n = len(slides)

    system = (
        "You simulate a student narrating a presentation slide-by-slide, to test an "
        "evaluation system. Write the spoken narration (as if transcribed from live "
        "speech) for EACH slide, fully in character for the described student profile. "
        "Output ONLY JSON."
    )
    user = (
        f"STUDENT PROFILE:\n{profile['style']}\n\n"
        f"Write the spoken narration for each of the {n} slides below. Stay in "
        f"character the whole way through and refer to each slide's actual content "
        f"(do not invent slides). Keep each slide's narration realistic for spoken "
        f"delivery.\n\nDECK:\n{_deck_text(slides)}\n\n"
        f'Return ONLY this JSON object: {{"slides":[{{"slide_number":1,"narration":"..."}}]}} '
        f"covering all {n} slides in order."
    )

    resp = await litellm.acompletion(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.75,
        max_tokens=4000,
        response_format={"type": "json_object"},
        **provider_kwargs,
    )
    raw = (resp.choices[0].message.content or "").strip()
    parsed = parse_json_loose(raw) or {}
    out: dict[int, str] = {}
    for item in (parsed.get("slides") or []):
        try:
            out[int(item["slide_number"])] = str(item.get("narration") or "").strip()
        except (KeyError, TypeError, ValueError):
            continue

    # Fallback for any missing slide: read the bullets (keeps seeding robust).
    for s in slides:
        num = s["slide_number"]
        if not out.get(num):
            bullets = " ".join(s.get("content") or []) or (s.get("title") or "")
            out[num] = bullets
    return out


def _delete_prior_test_sessions(sb, user_id: str) -> int:
    existing = (
        sb.table("sessions")
        .select("id")
        .eq("user_id", user_id)
        .like("title", f"{TITLE_PREFIX}%")
        .execute()
    ).data or []
    for row in existing:
        sb.table("sessions").delete().eq("id", row["id"]).execute()
    return len(existing)


async def seed_profile(sb, user_id: str, profile: dict, slides: list[dict]) -> str:
    label = profile["label"]
    wpm = profile["wpm"]

    # 1) transcript (generate + save to JSON for review)
    narration_by_num = await generate_transcript(profile, slides)
    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    (TRANSCRIPT_DIR / f"{profile['key']}.json").write_text(
        json.dumps(
            {"profile": profile["key"], "label": label, "wpm": wpm,
             "slides": [{"slide_number": s["slide_number"], "title": s.get("title"),
                         "narration": narration_by_num.get(s["slide_number"], "")} for s in slides]},
            indent=2, ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 2) session
    session = (
        sb.table("sessions").insert({
            "user_id": user_id,
            "title": f"{TITLE_PREFIX}{label}",
            "status": "evaluating",
            "personas_selected": PERSONAS,
            "slide_count": len(slides),
            "file_type": "pptx",
        }).execute()
    ).data[0]
    session_id = session["id"]

    # 3) slides
    sb.table("slides").insert([
        {"session_id": session_id, "slide_number": s["slide_number"],
         "title": s.get("title"), "content": s.get("content") or []}
        for s in slides
    ]).execute()
    slide_rows = (
        sb.table("slides").select("id,slide_number").eq("session_id", session_id).execute()
    ).data or []
    id_by_num = {r["slide_number"]: r["id"] for r in slide_rows}

    # 4) brief
    brief_text, tokens = await generate_brief(slides, PERSONAS, session_id)
    sb.table("presentation_briefs").upsert(
        {"session_id": session_id, "brief_text": brief_text, "token_count": tokens},
        on_conflict="session_id",
    ).execute()

    # 5) persona_configs (no custom instructions)
    sb.table("persona_configs").upsert([
        {"session_id": session_id, "persona": p, "custom_instruction": "",
         "toxicity_score": 0, "was_filtered": False}
        for p in PERSONAS
    ], on_conflict="session_id,persona").execute()

    # 6) slide_transcripts (+ synthesized timing) and a recordings row
    transcript_rows = []
    time_log = []
    cursor = 0.0
    full_parts = []
    for s in slides:
        num = s["slide_number"]
        text = narration_by_num.get(num, "")
        words = len(text.split())
        duration = round(words / wpm * 60, 2) if words else 0.0
        sid = id_by_num.get(num)
        if sid:
            transcript_rows.append({
                "session_id": session_id, "slide_id": sid, "slide_number": num,
                "transcript_text": text, "word_count": words, "duration_seconds": duration,
            })
        time_log.append({"slide": num, "start_seconds": round(cursor, 2)})
        cursor += duration
        full_parts.append(text)
    if transcript_rows:
        sb.table("slide_transcripts").insert(transcript_rows).execute()
    sb.table("recordings").upsert({
        "session_id": session_id,
        "audio_url": "simulated://no-audio",
        "slide_time_log": time_log,
        "full_transcript": "\n".join(full_parts),
        "transcript_words": [],
        "duration_seconds": round(cursor, 2),
    }, on_conflict="session_id").execute()

    # 7) run the real pipeline → evaluations + panel + viva + status complete
    await _run_full_pipeline(session_id)

    # 8) restore the descriptive label (pipeline auto-titles from the brief)
    sb.table("sessions").update({"title": f"{TITLE_PREFIX}{label}"}).eq("id", session_id).execute()

    return session_id


async def reeval(sb, user_id: str) -> None:
    """Re-run the evaluation pipeline on existing 'TEST · …' sessions in place.

    Reuses each session's already-seeded slides/brief/transcripts/persona_configs
    (no transcript regeneration) — use after changing prompt/model settings.
    """
    rows = (
        sb.table("sessions").select("id,title")
        .eq("user_id", user_id).like("title", f"{TITLE_PREFIX}%")
        .order("created_at").execute()
    ).data or []
    print(f"[reeval] {len(rows)} '{TITLE_PREFIX}…' session(s) to re-evaluate")
    ok, fail = 0, 0
    for i, r in enumerate(rows, 1):
        print(f"\n[{i}/{len(rows)}] {r['title']} …", flush=True)
        try:
            await _run_full_pipeline(r["id"])
            sb.table("sessions").update({"title": r["title"]}).eq("id", r["id"]).execute()
            ok += 1
            print(f"    done -> {r['id']}")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"    FAILED: {exc!r}")
    print(f"\n[reeval] complete — {ok} succeeded, {fail} failed.")


async def main() -> None:
    sb = get_admin_client()

    prof = (
        sb.table("profiles").select("id,email").eq("email", USER_EMAIL).execute()
    ).data or []
    if not prof:
        print(f"ERROR: no profile found for {USER_EMAIL}")
        sys.exit(1)
    user_id = prof[0]["id"]
    print(f"[seed] target user: {USER_EMAIL} ({user_id})")

    if "--reeval" in sys.argv:
        await reeval(sb, user_id)
        return

    if not PPTX_PATH.exists():
        print(f"ERROR: pptx not found at {PPTX_PATH}")
        sys.exit(1)
    slides = parse_pptx(PPTX_PATH.read_bytes())
    print(f"[seed] parsed {len(slides)} slides from {PPTX_PATH.name}")

    removed = _delete_prior_test_sessions(sb, user_id)
    if removed:
        print(f"[seed] removed {removed} prior '{TITLE_PREFIX}…' session(s)")

    ok, fail = 0, 0
    for i, profile in enumerate(PROFILES, 1):
        print(f"\n[{i}/{len(PROFILES)}] {profile['label']} ({profile['key']}) …", flush=True)
        try:
            sid = await seed_profile(sb, user_id, profile, slides)
            ok += 1
            print(f"    done -> session {sid}")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"    FAILED: {exc!r}")

    print(f"\n[seed] complete — {ok} succeeded, {fail} failed. "
          f"Transcripts saved in {TRANSCRIPT_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
