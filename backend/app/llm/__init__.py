"""
app/llm/__init__.py
-------------------
Public API of the LLM abstraction layer.

Project role: Makes the most commonly used objects importable from a single
  short path: `from app.llm import get_llm_client, model_registry`.

Modules in this package and the LiteLLM features they implement:
  client.py         → Model Access (unified entry point)
  model_access.py   → Model Access (model registry + task→model routing)
  cost_tracker.py   → Cost Tracking
  guardrails.py     → Guardrails
  observability.py  → LLM Observability
  rate_limiter.py   → Rate Limiting
  prompts/          → Prompt Management
  (passthrough via api/passthrough.py) → Pass-Through Endpoints
"""

from app.llm.client import get_llm_client, LLMClient
from app.llm.model_access import model_registry
from app.llm.cost_tracker import cost_tracker
from app.llm.rate_limiter import rate_limiter
from app.llm.prompts import prompt_manager

__all__ = [
    "get_llm_client",
    "LLMClient",
    "model_registry",
    "cost_tracker",
    "rate_limiter",
    "prompt_manager",
]
