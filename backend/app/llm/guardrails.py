"""
app/llm/guardrails.py
---------------------
FEATURE: Guardrails

Validates LLM inputs (before sending) and outputs (after receiving) to catch
problems before they propagate to users.

Project role: Acts as a safety layer around every LLM call. Input guardrails
  prevent oversized or injected prompts from reaching the API. Output guardrails
  catch malformed JSON, model refusals, and empty responses early so the caller
  gets a useful error rather than cryptic downstream failures.

Note on scope: User-provided text (custom persona instructions) is already
  filtered for toxicity by services/filter.py (Detoxify BERT) before reaching
  this layer. Guardrails here operate at the LLM-layer level.

LiteLLM feature covered: Guardrails
"""

import json
import re
from app.llm._config_loader import get_llm_config


class GuardrailError(Exception):
    """
    Raised when an input or output fails a guardrail check.
    Caught in LLMClient.chat() and converted to an HTTP 400 response.
    """
    pass


# Patterns that indicate a prompt injection attempt.
# These are common adversarial phrases used to override system instructions.
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"forget\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"you\s+are\s+now\s+.{0,40}(assistant|AI|bot|model)", re.I),
    re.compile(r"act\s+as\s+(if\s+you\s+are\s+)?a\s+different", re.I),
    re.compile(r"new\s+persona\s*:", re.I),
    re.compile(r"system\s*:\s*you\s+are", re.I),
    re.compile(r"jailbreak", re.I),
]

# Phrases that indicate the model refused to answer rather than generating content.
_REFUSAL_PATTERNS: list[re.Pattern] = [
    re.compile(r"I (cannot|can't|am unable to|won't|will not)", re.I),
    re.compile(r"I'm (unable|not able) to", re.I),
    re.compile(r"As an AI (language model|assistant)", re.I),
    re.compile(r"it (would be|is) (inappropriate|unethical)", re.I),
]


def _guardrails_cfg() -> dict:
    """Returns the guardrails section from litellm_config.yaml."""
    return get_llm_config().get("guardrails", {})


def validate_input(messages: list[dict]) -> None:
    """
    Validates the prompt messages before sending to the LLM API.

    Checks performed:
    1. Combined length of all message content is under max_prompt_length
       (configured in litellm_config.yaml under guardrails.max_prompt_length).
    2. If detect_injection is enabled, scans all messages for known prompt
       injection patterns and blocks if any are found.

    Args:
        messages: list of {"role": str, "content": str} dicts (the full prompt)

    Raises:
        GuardrailError: if any check fails — caller catches this and returns HTTP 400
    """
    cfg = _guardrails_cfg()
    max_len: int = cfg.get("max_prompt_length", 12000)
    detect_injection: bool = cfg.get("detect_injection", True)

    # Check 1: combined prompt length
    total_chars = sum(len(m.get("content") or "") for m in messages)
    if total_chars > max_len:
        raise GuardrailError(
            f"Prompt too long: {total_chars} characters exceeds the configured "
            f"limit of {max_len}. Reduce slide content or narration length."
        )

    # Check 2: injection patterns (only in user messages to avoid false positives on system prompts)
    if detect_injection:
        user_content = " ".join(
            m.get("content") or "" for m in messages if m.get("role") == "user"
        )
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(user_content):
                raise GuardrailError(
                    "Input blocked: prompt injection pattern detected. "
                    "If this is a false positive, disable detect_injection in litellm_config.yaml."
                )


def validate_output(response_text: str, task: str, expect_json: bool) -> None:
    """
    Validates the LLM response after receiving it.

    Checks performed:
    1. Response is not empty.
    2. If expect_json is True and validate_json_output is enabled, confirms
       the response is parseable as JSON (after stripping markdown fences).
    3. Checks for model refusal phrases.

    Args:
        response_text: raw text content from the LLM response
        task:          task name (used in error messages for debugging)
        expect_json:   True when the task requires a JSON response
                       (response_format == "json" in the prompt template)

    Raises:
        GuardrailError: if the response fails a check
    """
    cfg = _guardrails_cfg()

    # Check 1: not empty
    if not response_text or not response_text.strip():
        raise GuardrailError(f"LLM returned empty response for task '{task}'.")

    # Check 2: JSON validity
    if expect_json and cfg.get("validate_json_output", True):
        clean = response_text.strip()
        # Strip markdown code fences if present
        if clean.startswith("```"):
            clean = re.sub(r"^```[a-z]*\n?", "", clean, flags=re.I)
            clean = re.sub(r"\n?```$", "", clean)
            clean = clean.strip()
        try:
            json.loads(clean)
        except json.JSONDecodeError as exc:
            raise GuardrailError(
                f"LLM response for task '{task}' is not valid JSON: {exc}. "
                f"Raw response (first 200 chars): {response_text[:200]}"
            ) from exc

    # Check 3: refusal detection
    for pattern in _REFUSAL_PATTERNS:
        if pattern.search(response_text[:300]):
            raise GuardrailError(
                f"LLM appears to have refused the request for task '{task}'. "
                f"Response starts with: {response_text[:200]}"
            )


def parse_json_loose(content: str) -> dict | None:
    """
    Attempts to parse JSON from LLM output, tolerating markdown code fences
    and extracting the first {...} block if strict parsing fails.

    This is the project-wide JSON parser used by LLMClient.chat_json() when
    retrying after a JSON guardrail failure. Previously duplicated across
    personas.py, aggregator.py, and recommend.py — now centralised here.

    Args:
        content: raw LLM response text

    Returns:
        Parsed dict, or None if all parsing attempts fail
    """
    content = content.strip()

    # Attempt 1: strict JSON parse
    try:
        return json.loads(content)
    except Exception:
        pass

    # Attempt 2: strip markdown code fences then parse
    if content.startswith("```"):
        stripped = re.sub(r"^```[a-z]*\n?", "", content, flags=re.I)
        stripped = re.sub(r"\n?```$", "", stripped).strip()
        try:
            return json.loads(stripped)
        except Exception:
            pass

    # Attempt 3: extract first {...} block
    i = content.find("{")
    j = content.rfind("}")
    if i != -1 and j != -1 and j > i:
        try:
            return json.loads(content[i: j + 1])
        except Exception:
            return None

    return None
