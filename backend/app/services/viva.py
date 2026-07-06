"""
app/services/viva.py
--------------------
Generates likely viva / examiner questions for a presentation, one set per
selected evaluator persona.

Project role: The final AI step in the pipeline — runs after all persona
  evaluations and the panel verdict. For each selected persona (HOD, Class
  Teacher, Subject Expert) it asks the LLM to produce the questions THAT
  examiner would ask in a live viva of this presentation, each with a model
  answer and a short note on what the question tests. Questions are grounded in
  the deck (brief + slides + narration) and seeded with the persona's own
  evaluation highlights so they target real gaps.

  Replaces the previous per-slide "recommendations" feature, which only
  rephrased persona weaknesses into vague bullet edits.

LiteLLM integration:
  - System prompt lives in app/llm/prompts/templates/viva_questions.yaml
  - Persona lens is injected via {persona_label} / {persona_focus} system vars
  - All LLM calls go through get_llm_client().chat_json() (rate limiting,
    guardrails, cost tracking, JSON-retry handled there)
  - One call per persona, run concurrently via asyncio.gather
"""

import asyncio
import json
from app.llm.client import get_llm_client

# Human label + examiner lens for each evaluator persona. Mirrors the focus of
# the persona evaluation templates (hod_persona.yaml, class_teacher_persona.yaml,
# subject_teacher_persona.yaml).
_PERSONA_META: dict[str, dict[str, str]] = {
    "hod": {
        "label": "Head of Department (HOD)",
        "focus": (
            "You probe communication, clarity, confidence and professional "
            "delivery. You ask surface-level conceptual questions (definitions, "
            "purpose, real-world applications) and whether the student can "
            "explain ideas simply to a non-expert. You care less about deep "
            "technical minutiae."
        ),
    },
    "class_teacher": {
        "label": "Class Teacher",
        "focus": (
            "You balance content and delivery. You probe whether the student "
            "genuinely understands the concepts they presented, whether the "
            "narration matches the slides, and whether examples and terminology "
            "are used correctly. You ask 'why' and 'how' follow-ups."
        ),
    },
    "subject_teacher": {
        "label": "Subject Expert",
        "focus": (
            "You are the strictest examiner on technical accuracy and depth. You "
            "probe assumptions, methodology, correctness of claims, edge cases, "
            "limitations, and alternatives. You expect precise terminology and "
            "rigorous justification."
        ),
    },
}

_VALID_DIFFICULTY = {"easy", "medium", "hard"}
_MAX_QUESTIONS = 8


def _format_slides_with_narration(
    slides: list[dict],
    slide_transcripts: list[dict],
) -> str:
    """
    Renders slide bullets + the student's spoken narration per slide for the LLM.

    Mirrors the formatting used by personas.py so the model sees the same
    slide/narration context it was evaluated against.
    """
    narration_by_num = {
        t["slide_number"]: (t.get("transcript_text") or "").strip()
        for t in slide_transcripts
    }
    lines: list[str] = []
    for s in slides:
        n = s["slide_number"]
        lines.append(f"[Slide {n}] {s.get('title') or ''}".rstrip())
        bullets = s.get("content") or []
        if bullets:
            for b in bullets:
                lines.append(f"  - {b}")
        else:
            lines.append("  - (no bullets)")
        narration = narration_by_num.get(n) or "(silent / no speech detected)"
        lines.append(f"  Student narrated: {narration}")
    return "\n".join(lines)


def _report_highlights(report: dict | None) -> str:
    """
    Extracts a compact set of evaluation highlights from a persona's report so
    the viva questions can target the gaps that evaluator actually found.

    Returns an empty string if no usable report is available.
    """
    if not isinstance(report, dict) or report.get("error"):
        return ""
    parts: list[str] = []
    overall = report.get("overall") or {}
    if overall.get("summary"):
        parts.append(f"Your overall assessment: {overall['summary']}")
    if overall.get("top_improvement"):
        parts.append(f"Top improvement you noted: {overall['top_improvement']}")

    # Collect weaknesses + existing per-slide questions across slides (deduped, capped).
    weaknesses: list[str] = []
    seed_questions: list[str] = []
    for entry in report.get("slide_evaluations") or []:
        for w in entry.get("weaknesses") or []:
            if w and str(w) not in weaknesses:
                weaknesses.append(str(w))
        for q in entry.get("questions") or []:
            if q and str(q) not in seed_questions:
                seed_questions.append(str(q))
    if weaknesses:
        parts.append("Weak spots you flagged:\n- " + "\n- ".join(weaknesses[:8]))
    if seed_questions:
        parts.append("Questions you already hinted at:\n- " + "\n- ".join(seed_questions[:8]))
    return "\n\n".join(parts)


def _sanitize_questions(raw: object) -> list[dict]:
    """
    Coerces the LLM output into a clean list of question dicts with the expected
    fields, dropping malformed entries and capping the count.
    """
    if not isinstance(raw, list):
        return []
    clean: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        if not question:
            continue
        difficulty = str(item.get("difficulty") or "").strip().lower()
        if difficulty not in _VALID_DIFFICULTY:
            difficulty = "medium"
        clean.append({
            "question": question,
            "tests": str(item.get("tests") or "").strip(),
            "model_answer": str(item.get("model_answer") or "").strip(),
            "difficulty": difficulty,
        })
        if len(clean) >= _MAX_QUESTIONS:
            break
    return clean


async def _viva_for_persona(
    persona: str,
    brief: str,
    slides_block: str,
    report: dict | None,
    session_id: str,
) -> list[dict]:
    """
    Generates the viva question set for a single persona.

    Returns a list of question dicts (possibly empty if the LLM call fails — the
    pipeline continues so other personas still produce questions).
    """
    meta = _PERSONA_META.get(persona)
    if meta is None:
        return []

    highlights = _report_highlights(report)
    user_msg = (
        f"PRESENTATION BRIEF:\n{(brief or '').strip() or '(no brief)'}\n\n"
        f"SLIDE-BY-SLIDE CONTENT + NARRATION:\n{slides_block}\n\n"
        f"YOUR EVALUATION HIGHLIGHTS:\n{highlights or '(no evaluation available — use the deck above)'}\n\n"
        f"Generate the viva questions JSON for this presentation."
    )

    try:
        parsed = await get_llm_client().chat_json(
            task="viva_questions",
            user_message=user_msg,
            session_id=session_id,
            system_vars={
                "persona_label": meta["label"],
                "persona_focus": meta["focus"],
            },
        )
        return _sanitize_questions(parsed.get("questions"))
    except Exception as exc:  # noqa: BLE001
        print(f"[viva] generation failed for persona {persona}: {exc!r}")
        return []


async def generate_viva_questions(
    personas_selected: list[str],
    brief: str,
    slides: list[dict],
    slide_transcripts: list[dict],
    persona_reports: dict[str, dict],
    session_id: str,
) -> dict[str, list[dict]]:
    """
    Generates viva questions for every selected persona, concurrently.

    Args:
        personas_selected: persona keys for this session (subset of hod /
                           class_teacher / subject_teacher)
        brief:             presentation brief text
        slides:            list of slide dicts (slide_number, title, content)
        slide_transcripts: per-slide narration slices
        persona_reports:   {persona_key: evaluation_report_dict} from the pipeline
        session_id:        PresentAI session UUID — for rate limiting/cost tracking

    Returns:
        Dict of {persona_key: [question_dict, ...]}. Personas that yield no
        questions are omitted.

    Called by: app/api/evaluation.py after the evaluation pipeline finishes.
    """
    targets = [p for p in personas_selected if p in _PERSONA_META]
    if not targets:
        return {}

    slides_block = _format_slides_with_narration(slides, slide_transcripts)

    results = await asyncio.gather(*(
        _viva_for_persona(
            persona=p,
            brief=brief,
            slides_block=slides_block,
            report=persona_reports.get(p),
            session_id=session_id,
        )
        for p in targets
    ))

    return {p: qs for p, qs in zip(targets, results) if qs}
