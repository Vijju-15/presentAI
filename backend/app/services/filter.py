"""
Lightweight regex/keyword-based content filter for user-supplied persona
instructions. Replaces the earlier Detoxify (BERT) model — that pulled in
torch + a ~450MB checkpoint just to gate a short free-text field, which made
the backend image too heavy for free-tier hosting. A blocklist is enough
signal for this use case: it's a moderation gate on optional instruction
text, not a general-purpose toxicity classifier.
"""

import re

# Word-boundary matches, case-insensitive. Deliberately conservative (profanity,
# slurs, threats/violence, sexual harassment terms) — false negatives here just
# mean the instruction reaches the LLM, which has its own system-prompt guardrails.
_BLOCKLIST = [
    "fuck", "shit", "bitch", "asshole", "bastard", "cunt", "dick", "piss",
    "slut", "whore", "faggot", "nigger", "nigga", "retard", "rape",
    "kill yourself", "kys", "suicide bait",
    "i will kill", "i'll kill", "gonna kill you",
    "hate speech", "nazi",
    # Common compounds where the root isn't at a word boundary (\b won't
    # catch these on its own, e.g. "shit" inside "bullshit"):
    "bullshit", "motherfuck", "dumbfuck", "dipshit", "shithead", "horseshit",
]

# No trailing \b: catches inflected forms too (fucking, fucked, shitty,
# bitchy, ...) at the cost of matching unrelated words that merely start
# with a blocked root — an acceptable trade-off for a blocklist this size.
_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(term) for term in _BLOCKLIST) + r")",
    re.IGNORECASE,
)


def filter_instruction(text: str | None) -> dict:
    """
    Returns:
      {
        'clean_text': str,
        'was_filtered': bool,
        'score': float,
        'reason': Optional[str],
      }
    """
    if not text or not text.strip():
        return {"clean_text": "", "was_filtered": False, "score": 0.0, "reason": None}

    stripped = text.strip()
    if _PATTERN.search(stripped):
        return {
            "clean_text": "",
            "was_filtered": True,
            "score": 1.0,
            "reason": "Instruction removed: inappropriate content detected.",
        }
    return {
        "clean_text": stripped,
        "was_filtered": False,
        "score": 0.0,
        "reason": None,
    }
