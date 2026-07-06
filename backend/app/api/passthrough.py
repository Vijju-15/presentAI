"""
app/api/passthrough.py
----------------------
FEATURE: Pass-Through Endpoints

Exposes FastAPI routes under /api/llm/ that let authenticated users (and
internal tools) interact with the LLM layer directly — without going through
the presentation evaluation pipeline.

Project role: Provides inspection, testing, and cost visibility endpoints.
  Useful for verifying model configuration, checking daily spend, testing
  prompt changes before committing them, and confirming health of LLM providers.

All endpoints require JWT authentication (same as all other PresentAI routes)
so they are not publicly accessible.

Routes:
  POST /api/llm/chat         — send a prompt, get a completion (for testing)
  GET  /api/llm/models       — list all configured task→model assignments
  GET  /api/llm/costs        — today's total cost + recent call log
  GET  /api/llm/health       — rate limiter status + config summary
  POST /api/llm/models/set   — temporarily override a model at runtime (no restart)

LiteLLM feature covered: Pass-Through Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.deps import get_current_user
from app.llm.client import get_llm_client
from app.llm.model_access import model_registry
from app.llm.cost_tracker import cost_tracker
from app.llm.rate_limiter import rate_limiter
from app.llm._config_loader import get_llm_config

router = APIRouter()


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    """
    Request body for POST /api/llm/chat.
    Lets callers specify a task template (which determines model + system prompt)
    and provide a user message.
    """
    task: str = Field(
        description="Task/template name (e.g. 'brief', 'hod_persona'). "
                    "Determines which YAML template and model are used.",
        example="brief",
    )
    user_message: str = Field(
        description="The user-role content to send to the LLM.",
        example="Summarise: Slide 1 — Introduction to Neural Networks.",
    )
    system_vars: dict[str, str] = Field(
        default_factory=dict,
        description="Optional variables to substitute into the system prompt template. "
                    "e.g. {'custom_instruction': 'Focus on grammar.'}",
    )
    as_json: bool = Field(
        default=False,
        description="If true, expects a JSON response and parses it before returning.",
    )


class ModelOverrideRequest(BaseModel):
    """Request body for POST /api/llm/models/set."""
    task: str = Field(description="Task name to override (e.g. 'brief')")
    model: str = Field(
        description="LiteLLM model string to use (e.g. 'anthropic/claude-3-haiku-20240307')"
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/chat")
async def passthrough_chat(
    body: ChatRequest,
    user=Depends(get_current_user),
):
    """
    Sends a prompt through the full LiteLLM pipeline (rate limiting, guardrails,
    cost tracking, observability) and returns the LLM response.

    Use this for:
    - Testing a prompt template change before committing it
    - Verifying that a new model (e.g. after updating litellm_config.yaml) works correctly
    - Debugging evaluation output without running a full session

    Session ID is set to "passthrough:{user_id}" for cost tracking purposes.
    """
    session_id = f"passthrough:{user['sub']}"
    client = get_llm_client()
    try:
        if body.as_json:
            result = await client.chat_json(
                task=body.task,
                user_message=body.user_message,
                session_id=session_id,
                system_vars=body.system_vars or None,
            )
            return {"task": body.task, "response": result, "format": "json"}
        else:
            text = await client.chat(
                task=body.task,
                user_message=body.user_message,
                session_id=session_id,
                system_vars=body.system_vars or None,
            )
            return {"task": body.task, "response": text, "format": "text"}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"LLM call failed: {exc}") from exc


@router.get("/models")
async def list_models(user=Depends(get_current_user)):
    """
    Returns all model assignments from litellm_config.yaml.

    Use this to verify which model is being used for each task after updating
    the config file, without needing to run a full evaluation.
    """
    return {
        "models": model_registry.list_models(),
        "note": "Change models by editing app/config/litellm_config.yaml. "
                "No server restart needed for model name changes.",
    }


@router.post("/models/set")
async def set_model_override(
    body: ModelOverrideRequest,
    user=Depends(get_current_user),
):
    """
    Temporarily overrides the model for a task at runtime (in-memory, not persisted).

    The override lasts until the server restarts. For a permanent change, edit
    litellm_config.yaml directly.

    Use this to test a model switch without editing the config file.
    """
    try:
        model_registry.set_model(body.task, body.model)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "message": f"Model for task '{body.task}' overridden to '{body.model}' (runtime only).",
        "warning": "This override is lost on server restart. Edit litellm_config.yaml for persistence.",
    }


@router.get("/costs")
async def get_costs(user=Depends(get_current_user)):
    """
    Returns today's total LLM API spend and the 50 most recent cost log entries.

    Useful for monitoring daily budget consumption and identifying which tasks
    cost the most. All figures come from logs/llm_costs.jsonl.
    """
    cfg = get_llm_config()
    enabled = cfg.get("cost_tracking", {}).get("enabled", True)
    if not enabled:
        return {"enabled": False, "message": "Cost tracking is disabled in litellm_config.yaml."}

    return {
        "today_total_usd": cost_tracker.get_daily_total(),
        "note": "Groq free-tier calls may show $0.00 cost — the API returns 0 for free usage.",
        "recent_calls": cost_tracker.get_all_records(limit=50),
    }


@router.get("/health")
async def llm_health(user=Depends(get_current_user)):
    """
    Returns the health status of the LLM layer: configured models, rate limiter
    state, and which features are enabled.

    Use this after changing litellm_config.yaml to confirm the new config
    is loaded correctly and rate limits are as expected.
    """
    cfg = get_llm_config()
    return {
        "status": "ok",
        "configured_models": model_registry.list_models(),
        "features": {
            "cost_tracking": cfg.get("cost_tracking", {}).get("enabled", True),
            "observability": cfg.get("observability", {}).get("enabled", True),
            "guardrails": {
                "max_prompt_length": cfg.get("guardrails", {}).get("max_prompt_length", 12000),
                "detect_injection": cfg.get("guardrails", {}).get("detect_injection", True),
                "validate_json_output": cfg.get("guardrails", {}).get("validate_json_output", True),
            },
            "prompt_hot_reload": cfg.get("prompts", {}).get("hot_reload", True),
        },
        "rate_limiter": rate_limiter.get_status(),
    }
