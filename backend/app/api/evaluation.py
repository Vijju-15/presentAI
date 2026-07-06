from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from app.core.deps import get_current_user
from app.core.supabase_client import get_admin_client
from app.services.agents.graph import run_evaluation
from app.services.viva import generate_viva_questions


router = APIRouter()


async def _run_full_pipeline(session_id: str) -> None:
    sb = get_admin_client()
    try:
        sess = sb.table("sessions").select("*").eq("id", session_id).execute()
        if not sess.data:
            return
        session = sess.data[0]
        personas = session.get("personas_selected") or []
        if not personas:
            sb.table("sessions").update({"status": "error"}).eq("id", session_id).execute()
            return

        brief_resp = (
            sb.table("presentation_briefs")
            .select("brief_text")
            .eq("session_id", session_id)
            .execute()
        )
        brief_text = (brief_resp.data or [{}])[0].get("brief_text", "")

        slides = (
            sb.table("slides")
            .select("id,slide_number,title,content")
            .eq("session_id", session_id)
            .order("slide_number")
            .execute()
        ).data or []

        transcripts = (
            sb.table("slide_transcripts")
            .select("slide_number,transcript_text,word_count,duration_seconds")
            .eq("session_id", session_id)
            .order("slide_number")
            .execute()
        ).data or []
        # If no transcript at all (silent), fill stubs so the personas still get structure
        if not transcripts:
            transcripts = [
                {"slide_number": s["slide_number"], "transcript_text": "", "word_count": 0, "duration_seconds": 0}
                for s in slides
            ]

        config_rows = (
            sb.table("persona_configs")
            .select("persona,custom_instruction,was_filtered")
            .eq("session_id", session_id)
            .execute()
        ).data or []
        persona_configs = {
            r["persona"]: (r.get("custom_instruction") or "")
            for r in config_rows
            if not r.get("was_filtered")
        }

        # Run all personas + panel — session_id required for rate limiting and cost tracking
        results = await run_evaluation(
            personas_selected=personas,
            brief=brief_text,
            slides=slides,
            slide_transcripts=transcripts,
            persona_configs=persona_configs,
            session_id=session_id,
        )

        # Persist persona reports + panel report (upsert so re-runs are safe)
        for persona, payload in results["persona_reports"].items():
            sb.table("evaluations").upsert(
                {
                    "session_id": session_id,
                    "persona": persona,
                    "report": payload["report"],
                    "token_used": payload["tokens"],
                },
                on_conflict="session_id,persona",
            ).execute()
        panel_payload = results["panel"]
        sb.table("evaluations").upsert(
            {
                "session_id": session_id,
                "persona": "panel",
                "report": panel_payload["report"],
                "token_used": panel_payload["tokens"],
            },
            on_conflict="session_id,persona",
        ).execute()

        # Viva questions (one set per selected persona)
        persona_reports_flat = {p: r["report"] for p, r in results["persona_reports"].items()}
        viva_by_persona = await generate_viva_questions(
            personas_selected=personas,
            brief=brief_text,
            slides=slides,
            slide_transcripts=transcripts,
            persona_reports=persona_reports_flat,
            session_id=session_id,
        )
        sb.table("viva_questions").delete().eq("session_id", session_id).execute()
        viva_rows = [
            {
                "session_id": session_id,
                "persona": persona,
                "questions": questions,
            }
            for persona, questions in viva_by_persona.items()
            if questions
        ]
        if viva_rows:
            sb.table("viva_questions").insert(viva_rows).execute()

        sb.table("sessions").update({"status": "complete"}).eq("id", session_id).execute()

        # Auto-generate a 2-4 word session title from the brief (best-effort — never blocks completion)
        try:
            from app.llm.client import get_llm_client
            raw_title = await get_llm_client().chat("session_title", brief_text[:800], session_id)
            clean_title = raw_title.strip().strip('"').strip("'")[:100]
            if clean_title:
                sb.table("sessions").update({"title": clean_title}).eq("id", session_id).execute()
        except Exception:  # noqa: BLE001
            pass  # title generation is decorative — never fail the pipeline over it

    except Exception as exc:  # noqa: BLE001
        sb.table("sessions").update({"status": "error"}).eq("id", session_id).execute()
        print(f"[evaluation pipeline] error for session {session_id}: {exc!r}")
        raise


@router.post("/run/{session_id}")
async def trigger_run(
    session_id: str, background: BackgroundTasks, user=Depends(get_current_user)
):
    sb = get_admin_client()
    sess = (
        sb.table("sessions")
        .select("id,status")
        .eq("id", session_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    # Fire and forget — frontend polls /status
    background.add_task(_run_full_pipeline, session_id)
    return {"ok": True, "session_id": session_id}


@router.get("/{session_id}/reports")
async def get_reports(session_id: str, user=Depends(get_current_user)):
    sb = get_admin_client()
    sess = (
        sb.table("sessions").select("*").eq("id", session_id).eq("user_id", user.id).execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    rows = (
        sb.table("evaluations")
        .select("persona,report,token_used")
        .eq("session_id", session_id)
        .execute()
    ).data or []
    brief = (
        sb.table("presentation_briefs")
        .select("brief_text")
        .eq("session_id", session_id)
        .execute()
    ).data
    return {
        "session": sess.data[0],
        "brief": (brief or [{}])[0].get("brief_text"),
        "reports": rows,
    }
