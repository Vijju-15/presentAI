from supabase import create_client, Client
from app.core.config import settings


_admin_client: Client | None = None


def get_admin_client() -> Client:
    """
    Returns a Supabase client authenticated with the service role key.
    This bypasses RLS — use only inside trusted backend code.
    """
    global _admin_client
    if _admin_client is None:
        _admin_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    return _admin_client


def get_anon_client() -> Client:
    """A fresh anon client (used to validate user JWTs)."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
