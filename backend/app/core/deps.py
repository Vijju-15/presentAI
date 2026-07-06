from fastapi import Header, HTTPException, status
from app.core.supabase_client import get_anon_client


async def get_current_user(authorization: str = Header(..., alias="Authorization")):
    """
    Validates a Supabase JWT and returns the authenticated user.
    Frontend must send `Authorization: Bearer <access_token>`.
    """
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing Bearer token")

    token = authorization.split(" ", 1)[1].strip()
    client = get_anon_client()
    try:
        resp = client.auth.get_user(token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid or expired token: {exc}")

    user = getattr(resp, "user", None)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    return user
