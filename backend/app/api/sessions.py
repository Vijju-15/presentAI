from fastapi import APIRouter, Depends, HTTPException
from app.core.deps import get_current_user
from app.core.supabase_client import get_admin_client
from app.core.config import settings
from app.core.daily_window import get_window_bounds
from app.models.schemas import (
    SessionCreate,
    SessionTitleUpdate,
    PersonaConfigRequest,
    PersonaConfigResult,
)
from app.services.filter import filter_instruction
from app.services.brief import generate_brief

router = APIRouter()


def _ensure_profile(user_id: str, email: str) -> None:
    """Idempotently create the profile row in case the trigger missed it."""
    sb = get_admin_client()
    existing = sb.table("profiles").select("id").eq("id", user_id).execute()
    if not existing.data:
        sb.table("profiles").insert({"id": user_id, "email": email}).execute()


@router.post("")
async def create_session(payload: SessionCreate, user=Depends(get_current_user)):
    sb = get_admin_client()
    _ensure_profile(user.id, user.email or "")

    # daily session limit — anchored to 4:00 AM IST, not a rolling 24h window
    window_start_utc, next_reset_utc = get_window_bounds()
    limit = settings.MAX_SESSIONS_PER_DAY
    count_resp = (
        sb.table("sessions")
        .select("id", count="exact")
        .eq("user_id", user.id)
        .gte("created_at", window_start_utc.isoformat())
        .execute()
    )
    count = count_resp.count or 0
    if count >= limit:
        raise HTTPException(429, detail={
            "message": f"Daily session limit reached ({limit} per day). Resets at 4:00 AM IST.",
            "reset_at": next_reset_utc.isoformat(), "limit": limit, "used": count,
        })

    resp = (
        sb.table("sessions")
        .insert({"user_id": user.id, "title": payload.title, "status": "uploading"})
        .execute()
    )
    if not resp.data:
        raise HTTPException(500, "Failed to create session")
    return resp.data[0]


def _sign_slide_image(sb, path: str | None, ttl_seconds: int = 3600) -> str | None:
    if not path:
        return None
    try:
        res = sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET_SLIDES).create_signed_url(
            path, ttl_seconds
        )
        if isinstance(res, dict):
            return res.get("signedURL") or res.get("signedUrl") or res.get("signed_url")
        return None
    except Exception as exc:  # noqa: BLE001
        print(f"[sign url] failed for {path}: {exc!r}")
        return None


@router.get("/limit-status")
async def get_limit_status(user=Depends(get_current_user)):
    """
    Reports the caller's daily session-creation quota so the frontend can
    show remaining uploads + a countdown before they hit the 429.

    Registered before GET /{session_id} — otherwise Starlette would match
    "limit-status" as a `session_id` path param and this route would never
    be reached.
    """
    sb = get_admin_client()
    window_start_utc, next_reset_utc = get_window_bounds()
    limit = settings.MAX_SESSIONS_PER_DAY
    count_resp = (
        sb.table("sessions")
        .select("id", count="exact")
        .eq("user_id", user.id)
        .gte("created_at", window_start_utc.isoformat())
        .execute()
    )
    count = count_resp.count or 0
    return {
        "used": count,
        "limit": limit,
        "remaining": max(0, limit - count),
        "reset_at": next_reset_utc.isoformat(),
    }


@router.get("/{session_id}")
async def get_session(session_id: str, user=Depends(get_current_user)):
    sb = get_admin_client()
    resp = sb.table("sessions").select("*").eq("id", session_id).eq("user_id", user.id).execute()
    if not resp.data:
        raise HTTPException(404, "Session not found")
    sess = resp.data[0]
    slides = (
        sb.table("slides")
        .select("*")
        .eq("session_id", session_id)
        .order("slide_number")
        .execute()
    )
    slide_rows = slides.data or []
    for s in slide_rows:
        s["image_signed_url"] = _sign_slide_image(sb, s.get("image_url"))
    sess["slides"] = slide_rows
    return sess


@router.patch("/{session_id}")
async def update_session_title(
    session_id: str, payload: SessionTitleUpdate, user=Depends(get_current_user)
):
    sb = get_admin_client()
    sess = (
        sb.table("sessions")
        .select("id")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")
    title = payload.title.strip()
    if not title:
        raise HTTPException(400, "Title cannot be empty")
    sb.table("sessions").update({"title": title}).eq("id", session_id).execute()
    return {"id": session_id, "title": title}


def _purge_session_storage(sb, session_id: str) -> None:
    """
    Best-effort removal of every storage object belonging to a session.

    All three buckets (presentations, audio, slide-images) store files under a
    `{session_id}/...` prefix, so we list that folder and remove its contents.
    DB rows are cleaned up automatically via ON DELETE CASCADE when the session
    row is deleted — storage is not, which is why this runs first. Failures are
    swallowed so a storage hiccup never blocks deleting the session record.
    """
    buckets = (
        settings.SUPABASE_STORAGE_BUCKET_PRESENTATIONS,
        settings.SUPABASE_STORAGE_BUCKET_AUDIO,
        settings.SUPABASE_STORAGE_BUCKET_SLIDES,
    )
    for bucket_name in buckets:
        try:
            bucket = sb.storage.from_(bucket_name)
            existing = bucket.list(session_id)
            paths = [f"{session_id}/{f['name']}" for f in (existing or []) if f.get("name")]
            if paths:
                bucket.remove(paths)
        except Exception as exc:  # noqa: BLE001
            print(f"[delete session] storage cleanup failed for bucket {bucket_name}: {exc!r}")


@router.delete("/{session_id}")
async def delete_session(session_id: str, user=Depends(get_current_user)):
    """
    Permanently delete a session and everything attached to it.

    Useful when a user starts a session by mistake, forgets to speak, or simply
    wants to clean up. Verifies ownership, purges storage objects in all buckets,
    then deletes the session row — child rows (slides, briefs, persona configs,
    recordings, transcripts, evaluations, recommendations, viva_questions) are
    removed automatically via ON DELETE CASCADE.
    """
    sb = get_admin_client()
    sess = (
        sb.table("sessions")
        .select("id")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    _purge_session_storage(sb, session_id)
    sb.table("sessions").delete().eq("id", session_id).execute()
    return {"id": session_id, "deleted": True}


@router.get("/{session_id}/status")
async def get_session_status(session_id: str, user=Depends(get_current_user)):
    sb = get_admin_client()
    resp = (
        sb.table("sessions")
        .select("id,status,slide_count,personas_selected")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(404, "Session not found")
    return resp.data[0]


@router.get("")
async def list_sessions(user=Depends(get_current_user)):
    sb = get_admin_client()
    resp = (
        sb.table("sessions")
        .select("id,title,status,slide_count,personas_selected,created_at,completed_at")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )
    return resp.data or []


@router.post("/{session_id}/persona-config")
async def save_persona_config(
    session_id: str, payload: PersonaConfigRequest, user=Depends(get_current_user)
):
    sb = get_admin_client()
    # ownership check
    sess = (
        sb.table("sessions")
        .select("id")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    # filter & upsert each persona config
    instr_by_name = {c.persona: (c.custom_instruction or "") for c in payload.configs}
    results: list[PersonaConfigResult] = []
    for persona in payload.personas:
        filt = filter_instruction(instr_by_name.get(persona, ""))
        row = {
            "session_id": session_id,
            "persona": persona,
            "custom_instruction": filt["clean_text"],
            "toxicity_score": filt["score"],
            "was_filtered": filt["was_filtered"],
        }
        sb.table("persona_configs").upsert(row, on_conflict="session_id,persona").execute()
        results.append(
            PersonaConfigResult(
                persona=persona,
                was_filtered=filt["was_filtered"],
                toxicity_score=filt["score"],
                stored_text=filt["clean_text"],
            )
        )

    sb.table("sessions").update(
        {"personas_selected": payload.personas, "status": "briefing"}
    ).eq("id", session_id).execute()

    return {"results": [r.model_dump() for r in results]}


@router.post("/{session_id}/brief")
async def trigger_brief(session_id: str, user=Depends(get_current_user)):
    sb = get_admin_client()
    sess = (
        sb.table("sessions")
        .select("personas_selected")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")
    personas = sess.data[0].get("personas_selected") or []
    if not personas:
        raise HTTPException(400, "No personas selected")

    slides = (
        sb.table("slides")
        .select("slide_number,title,content")
        .eq("session_id", session_id)
        .order("slide_number")
        .execute()
    )
    if not slides.data:
        raise HTTPException(400, "No slides parsed for this session")

    # generate_brief is now async and requires session_id for rate limiting/cost tracking
    brief_text, tokens = await generate_brief(slides.data, personas, session_id)
    sb.table("presentation_briefs").upsert(
        {
            "session_id": session_id,
            "brief_text": brief_text,
            "token_count": tokens,
        },
        on_conflict="session_id",
    ).execute()
    sb.table("sessions").update({"status": "presenting"}).eq("id", session_id).execute()
    return {"brief_text": brief_text, "token_count": tokens}
