from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.core.deps import get_current_user
from app.core.supabase_client import get_admin_client
from app.core.config import settings
from app.services.parser import parse_pptx, parse_pdf
from app.services.render import render_to_pngs


router = APIRouter()


@router.post("/pptx-or-pdf")
async def upload_file(
    file: UploadFile = File(...),
    session_id: str = Form(...),
    user=Depends(get_current_user),
):
    if not file.filename or "." not in file.filename:
        raise HTTPException(400, "File must have an extension")
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ("pptx", "pdf"):
        raise HTTPException(400, "Only .pptx or .pdf allowed")

    sb = get_admin_client()
    sess = (
        sb.table("sessions").select("id").eq("id", session_id).eq("user_id", user.id).execute()
    )
    if not sess.data:
        raise HTTPException(404, "Session not found")

    content = await file.read()

    # 1) Upload the original to storage (overwrite if exists)
    storage_path = f"{session_id}/original.{ext}"
    bucket = sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET_PRESENTATIONS)
    try:
        bucket.remove([storage_path])
    except Exception:
        pass
    bucket.upload(
        storage_path,
        content,
        file_options={
            "content-type": "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            if ext == "pptx"
            else "application/pdf"
        },
    )

    # 2) Parse text (for evaluators)
    try:
        slides = parse_pptx(content) if ext == "pptx" else parse_pdf(content)
    except Exception as exc:  # noqa: BLE001
        sb.table("sessions").update({"status": "error"}).eq("id", session_id).execute()
        raise HTTPException(400, f"Failed to parse file: {exc}")

    if not slides:
        raise HTTPException(400, "No slides could be extracted from the file")
    if len(slides) > settings.MAX_SLIDES:
        raise HTTPException(400, f"Presentation has {len(slides)} slides — limit is {settings.MAX_SLIDES}")

    # 3) Render slide images (PDF: in-process; PPTX: via LibreOffice headless)
    #    Failure here is non-fatal — slides still work, just text-only on the present page.
    image_paths: list[str | None] = [None] * len(slides)
    try:
        images = render_to_pngs(content, ext)
        slides_bucket = sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET_SLIDES)
        # wipe previous renders for this session
        try:
            existing = slides_bucket.list(session_id)
            paths = [f"{session_id}/{f['name']}" for f in (existing or []) if f.get("name")]
            if paths:
                slides_bucket.remove(paths)
        except Exception:
            pass
        for i, img_bytes in enumerate(images, 1):
            path = f"{session_id}/slide_{i:03d}.png"
            slides_bucket.upload(path, img_bytes, file_options={"content-type": "image/png"})
            if i - 1 < len(image_paths):
                image_paths[i - 1] = path
    except Exception as exc:  # noqa: BLE001
        print(f"[render] slide image rendering failed (continuing with text-only): {exc!r}")

    # 4) Wipe + insert slide rows (with image_url where available)
    sb.table("slides").delete().eq("session_id", session_id).execute()
    rows = [
        {
            "session_id": session_id,
            "slide_number": s["slide_number"],
            "title": s["title"],
            "content": s["content"],
            "image_url": image_paths[s["slide_number"] - 1]
            if s["slide_number"] - 1 < len(image_paths) else None,
        }
        for s in slides
    ]
    sb.table("slides").insert(rows).execute()

    sb.table("sessions").update(
        {
            "file_url": storage_path,
            "file_type": ext,
            "slide_count": len(slides),
            "status": "selecting",
        }
    ).eq("id", session_id).execute()

    return {"session_id": session_id, "slide_count": len(slides), "slides": slides}
