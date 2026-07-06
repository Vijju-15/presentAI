"""
app/llm/cost_tracker.py
-----------------------
FEATURE: Cost Tracking

Records the USD cost of every LLM call using litellm.completion_cost() and
writes a structured log line to logs/llm_costs.jsonl.

Project role: Gives you visibility into how much each session costs in API
  spend. Useful for budgeting, comparing models, and identifying expensive tasks.
  The log file is append-only and human-readable (one JSON per line).

LiteLLM feature covered: Cost Tracking
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import litellm

from app.llm._config_loader import get_llm_config


class CostTracker:
    """
    Records LLM API costs per call and provides session/daily summaries.

    Log format (one JSON per line in logs/llm_costs.jsonl):
    {
        "ts":         "2026-06-22T10:30:00Z",   # ISO 8601 UTC timestamp
        "session_id": "abc-123",                  # PresentAI session UUID
        "task":       "brief",                    # task name (maps to template)
        "model":      "groq/llama-3.3-70b-versatile",
        "input_tokens":  120,
        "output_tokens": 412,
        "total_tokens":  532,
        "cost_usd":   0.000124                   # calculated by litellm.completion_cost()
    }
    """

    def _log_path(self) -> Path:
        """
        Resolves the cost log file path from litellm_config.yaml.
        Creates parent directories if they don't exist.
        """
        cfg = get_llm_config()
        rel = cfg.get("cost_tracking", {}).get("log_file", "logs/llm_costs.jsonl")
        path = Path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _is_enabled(self) -> bool:
        """Returns True if cost tracking is enabled in litellm_config.yaml."""
        cfg = get_llm_config()
        return bool(cfg.get("cost_tracking", {}).get("enabled", True))

    def record(self, session_id: str, task: str, response: Any) -> float:
        """
        Calculates the cost of a completed LLM response and appends it to the log.

        Args:
            session_id: PresentAI session UUID — used to group costs per session
            task:       task name (e.g. "brief", "hod_persona") — for filtering logs
            response:   the litellm ModelResponse object returned by litellm.acompletion()

        Returns:
            The calculated cost in USD (0.0 if cost tracking is disabled or fails)
        """
        if not self._is_enabled():
            return 0.0

        try:
            cost_usd: float = litellm.completion_cost(completion_response=response)
        except Exception:
            cost_usd = 0.0  # Groq free tier may return 0 cost; never crash on this

        usage = getattr(response, "usage", None)
        model_name = getattr(response, "model", "unknown")

        entry = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session_id": session_id,
            "task": task,
            "model": model_name,
            "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
            "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
            "total_tokens": getattr(usage, "total_tokens", 0) if usage else 0,
            "cost_usd": round(cost_usd, 8),
        }

        try:
            with open(self._log_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass  # Never let logging failures break the main request

        return cost_usd

    def get_session_cost(self, session_id: str) -> float:
        """
        Sums all recorded costs for a given session_id from the log file.

        Args:
            session_id: PresentAI session UUID to filter by

        Returns:
            Total cost in USD for that session (0.0 if no records found)
        """
        total = 0.0
        try:
            with open(self._log_path(), "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        if entry.get("session_id") == session_id:
                            total += entry.get("cost_usd", 0.0)
                    except json.JSONDecodeError:
                        continue
        except FileNotFoundError:
            pass
        return round(total, 8)

    def get_daily_total(self) -> float:
        """
        Sums all costs recorded today (UTC date) across all sessions.
        Used by the /api/llm/costs endpoint to show today's API spend.

        Returns:
            Total cost in USD for today (0.0 if no records found)
        """
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        total = 0.0
        try:
            with open(self._log_path(), "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        if entry.get("ts", "").startswith(today):
                            total += entry.get("cost_usd", 0.0)
                    except json.JSONDecodeError:
                        continue
        except FileNotFoundError:
            pass
        return round(total, 8)

    def get_all_records(self, limit: int = 100) -> list[dict]:
        """
        Returns the most recent cost log entries (newest first).
        Used by the /api/llm/costs pass-through endpoint.

        Args:
            limit: max number of records to return

        Returns:
            List of cost log entry dicts, newest first
        """
        records: list[dict] = []
        try:
            with open(self._log_path(), "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        except FileNotFoundError:
            pass
        return list(reversed(records))[:limit]


# Module-level singleton — import this, not the class directly.
cost_tracker = CostTracker()
