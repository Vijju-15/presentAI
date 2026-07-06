"""
app/core/daily_window.py
-------------------------
Daily session-limit window logic, anchored to a fixed reset time (4:00 AM
IST / Asia/Kolkata) instead of a rolling 24-hour window.

Project role: Single source of truth for "what counts as today" for the
  per-user daily session-creation limit. Both the session-creation limit
  check and the GET /limit-status endpoint in app/api/sessions.py call
  get_window_bounds() so the two can never disagree about the window.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
RESET_HOUR_IST = 4  # daily reset anchor: 4:00 AM IST


def get_window_bounds(now_utc: datetime | None = None) -> tuple[datetime, datetime]:
    """
    Returns (window_start_utc, next_reset_utc) for the current daily window.

    The window is anchored to 4:00 AM IST: if `now` (converted to IST) is
    before today's 4:00 AM IST, the current window started *yesterday* at
    4:00 AM IST and resets *today* at 4:00 AM IST. Otherwise (now is at or
    after today's 4:00 AM IST) the window started today at 4:00 AM IST and
    resets tomorrow at 4:00 AM IST.

    Both returned datetimes are UTC-aware, ready to pass straight into a
    Supabase `.gte("created_at", ...)` filter (via `.isoformat()`) or to
    serialize directly in an API response.

    Args:
        now_utc: Clock override for testing. Defaults to the real current
            time (`datetime.now(timezone.utc)`) when omitted.
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)

    now_ist = now_utc.astimezone(IST)
    today_reset_ist = now_ist.replace(
        hour=RESET_HOUR_IST, minute=0, second=0, microsecond=0
    )

    if now_ist < today_reset_ist:
        window_start_ist = today_reset_ist - timedelta(days=1)
        next_reset_ist = today_reset_ist
    else:
        window_start_ist = today_reset_ist
        next_reset_ist = today_reset_ist + timedelta(days=1)

    return window_start_ist.astimezone(timezone.utc), next_reset_ist.astimezone(timezone.utc)
