from app.core.supabase_client import get_admin_client


def ensure_profile(user_id: str, email: str) -> None:
    """Idempotently create the profile row in case the trigger missed it."""
    sb = get_admin_client()
    existing = sb.table("profiles").select("id").eq("id", user_id).execute()
    if not existing.data:
        sb.table("profiles").insert({"id": user_id, "email": email}).execute()
