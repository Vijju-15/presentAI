"""
app/api/feedback.py
--------------------
Feature-suggestion / feedback submission endpoint.

- POST /api/feedback  → stores a short piece of user feedback (name, email,
  1-5 rating, free-text message) against the authenticated user.

This is a simple write-only endpoint: no listing/reading is exposed here,
it just mirrors create_session's insert + error-handling pattern.
"""

from fastapi import APIRouter, Depends, HTTPException
from app.core.deps import get_current_user
from app.core.supabase_client import get_admin_client
from app.core.profiles import ensure_profile
from app.models.schemas import FeedbackCreate

router = APIRouter()


@router.post("")
async def create_feedback(payload: FeedbackCreate, user=Depends(get_current_user)):
    sb = get_admin_client()
    ensure_profile(user.id, user.email or "")
    resp = (
        sb.table("feedback")
        .insert(
            {
                "user_id": user.id,
                "name": payload.name.strip(),
                "email": payload.email.strip(),
                "rating": payload.rating,
                "message": payload.message.strip(),
            }
        )
        .execute()
    )
    if not resp.data:
        raise HTTPException(500, "Failed to submit feedback")
    return resp.data[0]
