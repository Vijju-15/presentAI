"""
app/services/agents/aggregator.py
----------------------------------
Panel Moderator — synthesises all three persona evaluation reports into one
justified verdict.

Project role: The final LLM step in the evaluation pipeline. Runs AFTER all
  three persona evaluators (HOD, Class Teacher, Subject Expert) have completed.
  Identifies consensus, resolves disagreements, and produces a single panel
  verdict with per-slide final scores, a justified summary, one critical
  improvement, and one hidden strength.

LiteLLM integration:
  - System prompt moved to app/llm/prompts/templates/panel_aggregator.yaml
  - JSON retry logic removed (now in LLMClient.chat_json)
  - Groq SDK singleton removed
  - Direct Groq calls replaced with get_llm_client().chat_json()
"""

import json
from app.llm.client import get_llm_client


async def aggregate_panel(
    reports_by_persona: dict[str, dict],
    session_id: str,
) -> dict:
    """
    Synthesises individual persona evaluation reports into a single panel verdict.

    Passes all persona reports to the Panel Moderator LLM, which is instructed
    to NOT average scores but to identify consensus, flag disagreements, and
    produce a justified final score per dimension.

    System prompt is loaded from app/llm/prompts/templates/panel_aggregator.yaml.
    Model is read from litellm_config.yaml under models.tasks.panel_aggregator.

    Args:
        reports_by_persona: dict mapping persona key → parsed evaluation report dict.
                            May contain fewer than 3 personas if some were not
                            selected or failed.
                            e.g. {"hod": {...}, "class_teacher": {...}}
        session_id:         PresentAI session UUID — for rate limiting and cost tracking

    Returns:
        Dict with keys:
            report (dict): parsed JSON panel verdict from the LLM
            tokens (int):  0 (token count recorded internally by CostTracker)

    Called by: app/services/agents/graph.py (run_evaluation) after all personas finish
    """
    # Filter out empty/None persona reports before sending to the moderator
    bundle = {k: v for k, v in reports_by_persona.items() if v}

    user_msg = (
        "INDIVIDUAL EVALUATOR REPORTS (JSON, keyed by persona):\n\n"
        + json.dumps(bundle, ensure_ascii=False, indent=2)
        + "\n\nSynthesise a single panel verdict per the schema. Return ONE JSON object only."
    )

    # chat_json() loads the system prompt from panel_aggregator.yaml,
    # calls LiteLLM with the configured model, and handles JSON retry.
    parsed = await get_llm_client().chat_json(
        task="panel_aggregator",
        user_message=user_msg,
        session_id=session_id,
    )

    parsed.setdefault("persona", "panel")
    return {"report": parsed, "tokens": 0}
