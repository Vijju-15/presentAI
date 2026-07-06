"""
app/llm/rate_limiter.py
-----------------------
FEATURE: Rate Limiting

Enforces per-session and global daily limits on LLM API calls to prevent
runaway costs and protect Groq free-tier quotas.

Project role: Acts as a gatekeeper before every LLM call in LLMClient.chat().
  Limits are configured in litellm_config.yaml under rate_limits — no code
  changes needed to adjust them.

Implementation: In-memory token bucket per session_id. The daily token counter
  is also in-memory, so it resets if the server restarts. For production,
  replace with Redis or a database-backed counter.

LiteLLM feature covered: Rate Limiting
"""

import time
from collections import defaultdict
from fastapi import HTTPException

from app.llm._config_loader import get_llm_config


class _SessionBucket:
    """
    Token bucket for one session — tracks request count and timestamps
    within a sliding 60-second window.
    """
    def __init__(self):
        self.timestamps: list[float] = []  # rolling window of call timestamps


class RateLimiter:
    """
    In-memory rate limiter that enforces per-session requests-per-minute
    and a global daily token budget across all sessions.

    Limits are read from litellm_config.yaml on every check so you can
    change them without restarting the server.

    Usage:
        from app.llm.rate_limiter import rate_limiter
        rate_limiter.check(session_id)   # raises HTTP 429 if limit exceeded
        rate_limiter.record_tokens(session_id, token_count)  # after a call
    """

    def __init__(self):
        # Per-session request buckets: {session_id: _SessionBucket}
        self._buckets: dict[str, _SessionBucket] = defaultdict(_SessionBucket)
        # Daily token accumulator: resets when date changes
        self._daily_tokens: int = 0
        self._daily_date: str = ""

    def _cfg(self) -> dict:
        """Returns the rate_limits section from litellm_config.yaml."""
        return get_llm_config().get("rate_limits", {})

    def _today(self) -> str:
        """Returns today's date string in YYYY-MM-DD format (UTC)."""
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _reset_daily_if_needed(self) -> None:
        """
        Resets the daily token counter when the UTC date changes.
        Called at the start of every check() to ensure the counter is fresh.
        """
        today = self._today()
        if self._daily_date != today:
            self._daily_tokens = 0
            self._daily_date = today

    def check(self, session_id: str) -> None:
        """
        Checks whether a new LLM call is allowed for the given session.

        Enforces:
        1. Per-session requests-per-minute limit (sliding 60-second window)
        2. Global daily token budget across all sessions

        Args:
            session_id: PresentAI session UUID to check and update

        Raises:
            HTTPException(429): if any rate limit is exceeded.
                The detail message explains which limit was hit.
        """
        self._reset_daily_if_needed()
        cfg = self._cfg()
        rpm_limit: int = cfg.get("requests_per_minute", 30)
        daily_token_limit: int = cfg.get("tokens_per_day", 500000)

        # Check 1: daily token budget
        if self._daily_tokens >= daily_token_limit:
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Daily token budget of {daily_token_limit:,} tokens has been reached. "
                    "The counter resets at midnight UTC. "
                    "You can raise the limit in litellm_config.yaml under rate_limits.tokens_per_day."
                ),
            )

        # Check 2: per-session requests per minute (sliding window)
        bucket = self._buckets[session_id]
        now = time.monotonic()
        window_start = now - 60.0
        # Prune timestamps outside the current 60s window
        bucket.timestamps = [t for t in bucket.timestamps if t > window_start]

        if len(bucket.timestamps) >= rpm_limit:
            oldest_in_window = bucket.timestamps[0]
            retry_after = int(60 - (now - oldest_in_window)) + 1
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Rate limit exceeded: {rpm_limit} LLM calls per minute per session. "
                    f"Retry after {retry_after} seconds. "
                    "Raise the limit in litellm_config.yaml under rate_limits.requests_per_minute."
                ),
                headers={"Retry-After": str(retry_after)},
            )

        # All checks passed — record this call attempt
        bucket.timestamps.append(now)

    def record_tokens(self, session_id: str, token_count: int) -> None:
        """
        Adds the token count from a completed call to the daily accumulator.
        Call this after a successful LLM response to keep the daily budget current.

        Args:
            session_id:  session UUID (kept for future per-session token tracking)
            token_count: total tokens used in the call (input + output)
        """
        self._reset_daily_if_needed()
        self._daily_tokens += max(0, token_count)

    def reset_session(self, session_id: str) -> None:
        """
        Clears the rate limit bucket for a session.
        Call this when a session is completed so its slot is freed immediately.

        Args:
            session_id: PresentAI session UUID to clear
        """
        self._buckets.pop(session_id, None)

    def get_status(self) -> dict:
        """
        Returns current rate limiter state for the /api/llm/health endpoint.

        Returns:
            Dict with daily_tokens_used, daily_token_limit, active_sessions count
        """
        self._reset_daily_if_needed()
        cfg = self._cfg()
        return {
            "daily_tokens_used": self._daily_tokens,
            "daily_token_limit": cfg.get("tokens_per_day", 500000),
            "requests_per_minute_limit": cfg.get("requests_per_minute", 30),
            "active_sessions": len(self._buckets),
        }


# Module-level singleton — import this, not the class directly.
rate_limiter = RateLimiter()
