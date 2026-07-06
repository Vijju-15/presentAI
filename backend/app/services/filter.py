from detoxify import Detoxify

_model: Detoxify | None = None
_THRESHOLD = 0.6


def preload_model() -> None:
    """Load the BERT toxicity model. Call once at app startup."""
    global _model
    if _model is None:
        _model = Detoxify("original")


def get_model() -> Detoxify:
    if _model is None:
        preload_model()
    assert _model is not None
    return _model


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

    results = get_model().predict(text)
    toxicity = float(results.get("toxicity", 0))
    obscene = float(results.get("obscene", 0))
    threat = float(results.get("threat", 0))
    insult = float(results.get("insult", 0))
    max_score = max(toxicity, obscene, threat, insult)

    if max_score >= _THRESHOLD:
        return {
            "clean_text": "",
            "was_filtered": True,
            "score": round(max_score, 3),
            "reason": "Instruction removed: inappropriate content detected.",
        }
    return {
        "clean_text": text.strip(),
        "was_filtered": False,
        "score": round(max_score, 3),
        "reason": None,
    }
