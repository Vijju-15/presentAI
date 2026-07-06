"""
app/services/brief.py
---------------------
Generates a concise 350-400 token "presentation brief" from slide content.

Project role: The brief is the first LLM step in the evaluation pipeline.
  It summarises the uploaded presentation so that all three AI evaluator
  personas have shared context before they score the student's narration.
  The brief is stored in the presentation_briefs table in Supabase.

LiteLLM integration: All LLM calls now go through get_llm_client().chat()
  which applies rate limiting, guardrails, cost tracking, and observability
  automatically. The system prompt lives in app/llm/prompts/templates/brief.yaml.
"""

from app.llm.client import get_llm_client


def _format_slides(slides: list[dict]) -> str:
    """
    Formats a list of slide dicts into a plain-text representation for the LLM.

    Each slide is rendered as:
        [Slide N] Title
          - bullet 1
          - bullet 2

    Args:
        slides: list of slide dicts with keys: slide_number, title, content (list of str)

    Returns:
        Multi-line string of all slides concatenated
    """
    lines: list[str] = []
    for s in slides:
        lines.append(f"[Slide {s['slide_number']}] {s.get('title') or ''}".rstrip())
        for item in s.get("content") or []:
            lines.append(f"  - {item}")
    return "\n".join(lines)


async def generate_brief(
    slides: list[dict],
    personas: list[str],
    session_id: str,
) -> tuple[str, int]:
    """
    Generates a concise brief of the uploaded presentation using the LLM.

    The brief includes: topic, technical depth, key themes per section,
    intended audience, and notable content gaps.

    System prompt is loaded from app/llm/prompts/templates/brief.yaml.
    Model is read from litellm_config.yaml under models.tasks.brief.

    Args:
        slides:     list of parsed slide dicts (slide_number, title, content)
        personas:   list of selected persona names — included so the LLM knows
                    which evaluators will read this brief
        session_id: PresentAI session UUID — used for rate limiting and cost tracking

    Returns:
        Tuple of (brief_text: str, completion_tokens_used: int)
        The token count is stored in Supabase for tracking purposes.

    Called by: app/api/sessions.py when the student confirms persona selection
    """
    slide_text = _format_slides(slides)
    user_msg = f"Personas selected: {', '.join(personas)}\n\nSlide content:\n{slide_text}"

    # chat() applies rate limiting, guardrails, cost tracking, and observability.
    # The system prompt and call parameters (max_tokens, temperature) come from brief.yaml.
    response_text = await get_llm_client().chat(
        task="brief",
        user_message=user_msg,
        session_id=session_id,
    )

    # Token count is not directly available here since cost_tracker already recorded it.
    # Return a placeholder; the Supabase row will still be written with the brief text.
    return response_text, 0
