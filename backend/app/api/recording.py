import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.core.deps import get_current_user
from app.core.supabase_client import get_admin_client
from app.core.config import settings
from app.services.transcription import transcribe_audio, map_transcript_to_slides


router = APIRouter()


@router.post("/upload")
async def upload_recording(
    audio: UploadFile = File(...),
    session_id: str = Form(...),
    time_log: str = Form(...),
    user=Depends(get_current_user),
):
    sb = get_admin_client()
    sess = (
        sb.table("sessions").select("id").eq("id", session_id).eq("user_id", user.id).execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    try:
        time_log_parsed = json.loads(time_log)
        assert isinstance(time_log_parsed, list)
    except Exception:
        raise HTTPException(400, "time_log must be a JSON array")

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(400, "Empty audio file")

    # Upload to storage
    storage_path = f"{session_id}/recording.webm"
    bucket = sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET_AUDIO)
    try:
        bucket.remove([storage_path])
    except Exception:
        pass
    bucket.upload(storage_path, audio_bytes, file_options={"content-type": audio.content_type or "audio/webm"})

    sb.table("sessions").update({"status": "transcribing"}).eq("id", session_id).execute()

    # Transcribe — now async, requires session_id for rate limiting
    try:
        result = await transcribe_audio(
            audio_bytes,
            filename=audio.filename or "recording.webm",
            session_id=session_id,
        )
    except Exception as exc:  # noqa: BLE001
        sb.table("sessions").update({"status": "error"}).eq("id", session_id).execute()
        raise HTTPException(500, f"Transcription failed: {exc}")

    # Persist recording metadata
    sb.table("recordings").upsert(
        {
            "session_id": session_id,
            "audio_url": storage_path,
            "slide_time_log": time_log_parsed,
            "full_transcript": result["full_text"],
            "transcript_words": result["words"],
            "duration_seconds": result["duration"],
        },
        on_conflict="session_id",
    ).execute()

    # Slice transcript per slide
    per_slide = map_transcript_to_slides(result["words"], time_log_parsed, result["duration"])
    slides = (
        sb.table("slides")
        .select("id,slide_number")
        .eq("session_id", session_id)
        .execute()
    )
    by_num = {s["slide_number"]: s["id"] for s in (slides.data or [])}

    sb.table("slide_transcripts").delete().eq("session_id", session_id).execute()
    rows = []
    for entry in per_slide:
        sid = by_num.get(entry["slide_number"])
        if not sid:
            continue
        rows.append(
            {
                "session_id": session_id,
                "slide_id": sid,
                "slide_number": entry["slide_number"],
                "transcript_text": entry["transcript_text"],
                "word_count": entry["word_count"],
                "duration_seconds": entry["duration_seconds"],
            }
        )
    if rows:
        sb.table("slide_transcripts").insert(rows).execute()

    sb.table("sessions").update({"status": "evaluating"}).eq("id", session_id).execute()

    return {
        "session_id": session_id,
        "duration": result["duration"],
        "slide_count": len(per_slide),
    }
