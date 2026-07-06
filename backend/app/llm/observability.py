"""
app/llm/observability.py
------------------------
FEATURE: LLM Observability

Registers LiteLLM success/failure callbacks that fire automatically after every
litellm.acompletion() call. Logs structured records to logs/llm_calls.jsonl.

Project role: Gives you a full audit trail of every LLM call — model used,
  latency, token count, task name, session, and error info on failures.
  No code changes are needed to add more fields; edit the log_entry dict below.

LiteLLM feature covered: LLM Observability

How it works:
  - litellm.success_callback is a list of callables that LiteLLM invokes after
    every successful completion.
  - litellm.failure_callback is invoked on any exception.
  - These are registered once in main.py at startup via init_observability().
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.llm._config_loader import get_llm_config


def _log_path() -> Path:
    """
    Resolves the observability log file path from litellm_config.yaml.
    Creates parent directories if they don't exist.
    """
    cfg = get_llm_config()
    rel = cfg.get("observability", {}).get("log_file", "logs/llm_calls.jsonl")
    path = Path(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _is_enabled() -> bool:
    """Returns True if observability logging is enabled in litellm_config.yaml."""
    cfg = get_llm_config()
    return bool(cfg.get("observability", {}).get("enabled", True))


def _append_log(entry: dict) -> None:
    """
    Appends a single JSON entry to the observability log file.
    Silently swallows IO errors so a log failure never breaks a user request.

    Args:
        entry: dict to serialise as one JSON line
    """
    try:
        with open(_log_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def on_success(kwargs: dict, response: Any, start_time: float, end_time: float) -> None:
    """
    LiteLLM success callback — fires after every successful litellm.acompletion() call.

    Called automatically by LiteLLM with:
        kwargs:     the original call arguments (model, messages, metadata, etc.)
        response:   the litellm ModelResponse object
        start_time: Unix timestamp of when the call started
        end_time:   Unix timestamp of when the response was received

    Logs: timestamp, session_id, task, model, token counts, latency_ms
    """
    if not _is_enabled():
        return

    usage = getattr(response, "usage", None)
    metadata = kwargs.get("metadata") or {}

    entry = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "success",
        "session_id": metadata.get("session_id", "unknown"),
        "task": metadata.get("task", "unknown"),
        "model": kwargs.get("model", getattr(response, "model", "unknown")),
        "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
        "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
        "total_tokens": getattr(usage, "total_tokens", 0) if usage else 0,
        "latency_ms": round((end_time - start_time) * 1000, 1),
    }
    _append_log(entry)


def on_failure(kwargs: dict, exception: Exception, start_time: float, end_time: float) -> None:
    """
    LiteLLM failure callback — fires when litellm.acompletion() raises an exception.

    Called automatically by LiteLLM with:
        kwargs:     the original call arguments
        exception:  the exception that was raised
        start_time: Unix timestamp of when the call started
        end_time:   Unix timestamp of when the exception occurred

    Logs: timestamp, session_id, task, model, error type, error message, latency_ms
    """
    if not _is_enabled():
        return

    metadata = kwargs.get("metadata") or {}

    entry = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "failure",
        "session_id": metadata.get("session_id", "unknown"),
        "task": metadata.get("task", "unknown"),
        "model": kwargs.get("model", "unknown"),
        "error_type": type(exception).__name__,
        "error_message": str(exception)[:500],
        "latency_ms": round((end_time - start_time) * 1000, 1),
    }
    _append_log(entry)


def init_observability() -> None:
    """
    Registers the success and failure callbacks with LiteLLM.
    Called once at application startup from app/main.py.

    After this runs, every litellm.acompletion() call automatically triggers
    on_success() or on_failure() — no per-call instrumentation needed.
    """
    import litellm  # imported here to avoid circular init issues

    if on_success not in litellm.success_callback:
        litellm.success_callback.append(on_success)

    if on_failure not in litellm.failure_callback:
        litellm.failure_callback.append(on_failure)
