"""
app/llm/client.py
-----------------
FEATURE: Model Access (unified entry point) + all 7 LiteLLM features wired together

The single entry point for ALL LLM calls in PresentAI.
Every service (brief, personas, aggregator, recommend, transcription) calls this
module instead of the Groq SDK directly.

Project role: Replaces the scattered Groq singleton pattern across service files
  with a single class that automatically applies rate limiting, guardrails, cost
  tracking, and observability to every call — with zero per-service instrumentation.

Flow for chat():
  1. PromptManager renders the system prompt from YAML template
  2. RateLimiter.check() — raises 429 if session is over-limit
  3. Guardrails.validate_input() — raises 400 if prompt is too long or injected
  4. litellm.acompletion() — calls the configured model
  5. Guardrails.validate_output() — catches empty/refusal/bad JSON
  6. If JSON is expected and parse fails → retry once with correction prompt
  7. CostTracker.record() — appends cost to logs/llm_costs.jsonl
  8. RateLimiter.record_tokens() — updates daily token counter

Transcribe() keeps a direct Groq SDK call because LiteLLM does not support
Groq's verbose_json + timestamp_granularities parameters needed for word-level timing.

LiteLLM features covered: Model Access, Cost Tracking, Guardrails,
  LLM Observability, Rate Limiting, Prompt Management (via PromptManager)
"""

import asyncio
from typing import Any

import litellm
from groq import Groq

from app.core.config import settings
from app.llm._config_loader import get_llm_config
from app.llm.model_access import model_registry
from app.llm.cost_tracker import cost_tracker
from app.llm.rate_limiter import rate_limiter
from app.llm.guardrails import GuardrailError, validate_input, validate_output, parse_json_loose
from app.llm.prompts import prompt_manager


# Suppress LiteLLM's verbose startup logging; keep only errors.
litellm.set_verbose = False


class LLMClient:
    """
    Unified async LLM client for PresentAI.

    All methods are async. Services that previously used blocking Groq SDK calls
    with asyncio.to_thread() now use native async via litellm.acompletion().

    Singleton: use get_llm_client() to get the shared instance.
    """

    def __init__(self):
        # Groq SDK client kept ONLY for Whisper transcription (LiteLLM limitation)
        self._groq: Groq | None = None

    def _get_groq(self) -> Groq:
        """
        Lazy-initialises the raw Groq SDK client.
        Used only for audio transcription — all text LLM calls go through LiteLLM.
        """
        if self._groq is None:
            self._groq = Groq(api_key=settings.GROQ_API_KEY)
        return self._groq

    async def chat(
        self,
        task: str,
        user_message: str,
        session_id: str,
        system_vars: dict[str, str] | None = None,
    ) -> str:
        """
        Makes an async LLM chat call for the given task, applying all guardrails,
        cost tracking, and observability automatically.

        Args:
            task:         YAML template name (e.g. "brief", "hod_persona").
                          Determines which model to use (via ModelRegistry) and
                          which system prompt to render (via PromptManager).
            user_message: Dynamic user-role content constructed by the calling service.
            session_id:   PresentAI session UUID — used for rate limiting and cost logs.
            system_vars:  Optional variables to substitute into the system prompt template.
                          e.g. {"custom_instruction": "Focus on delivery speed."}

        Returns:
            Raw text content from the LLM response (stripped of leading/trailing whitespace).

        Raises:
            HTTPException(429): if rate limit exceeded
            HTTPException(400): if guardrail blocks the input
            GuardrailError:     if output is empty or a refusal (caught and re-raised by caller)
        """
        # Step 1: Render prompt from YAML template
        meta = prompt_manager.get_meta(task)
        messages = prompt_manager.build_messages(
            task, user_message, **(system_vars or {})
        )
        expect_json = meta.get("response_format") == "json"

        # Step 2: Rate limit check
        rate_limiter.check(session_id)

        # Step 3: Input guardrail
        validate_input(messages)

        # Step 4: Call LLM via LiteLLM
        model = model_registry.get_model(task)
        provider_kwargs = model_registry.get_provider_kwargs(model)
        call_kwargs: dict = {
            "model": model,
            "messages": messages,
            "max_tokens": meta.get("max_tokens", 800),
            "temperature": meta.get("temperature", 0.3),
            "metadata": {
                "session_id": session_id,
                "task": task,
            },
            **provider_kwargs,
        }
        if expect_json:
            call_kwargs["response_format"] = {"type": "json_object"}
        try:
            response = await litellm.acompletion(**call_kwargs)
        except Exception as exc:
            # Some providers reject response_format; retry without it
            err = str(exc).lower()
            if expect_json and any(k in err for k in ("response_format", "json", "unsupported")):
                call_kwargs.pop("response_format", None)
                response = await litellm.acompletion(**call_kwargs)
            else:
                raise

        raw_text: str = (response.choices[0].message.content or "").strip()

        # Step 5: Output guardrail
        validate_output(raw_text, task, expect_json)

        # Step 6: Cost tracking
        usage = getattr(response, "usage", None)
        total_tokens = getattr(usage, "total_tokens", 0) if usage else 0
        cost_tracker.record(session_id, task, response)
        rate_limiter.record_tokens(session_id, total_tokens)

        return raw_text

    async def chat_json(
        self,
        task: str,
        user_message: str,
        session_id: str,
        system_vars: dict[str, str] | None = None,
    ) -> dict:
        """
        Like chat(), but parses the response as JSON and retries once if parsing fails.

        This replaces the retry logic that was previously duplicated in
        personas.py, aggregator.py, and recommend.py.

        Args:
            task:         YAML template name (must have response_format: json)
            user_message: Dynamic user-role content
            session_id:   PresentAI session UUID
            system_vars:  Optional system prompt variables

        Returns:
            Parsed dict from the LLM JSON response.
            On persistent parse failure, returns {"error": "parse_failed", "raw": "..."}
            so the pipeline can continue rather than crashing.
        """
        raw_text = await self.chat(task, user_message, session_id, system_vars)
        parsed = parse_json_loose(raw_text)

        if parsed is not None:
            return parsed

        # Retry once with an explicit JSON correction message
        messages = prompt_manager.build_messages(task, user_message, **(system_vars or {}))
        messages.append({"role": "assistant", "content": raw_text})
        messages.append({
            "role": "user",
            "content": (
                "Your previous response was not valid JSON. "
                "Respond with ONLY the JSON object matching the schema. "
                "No markdown, no preamble, no explanation."
            ),
        })

        model = model_registry.get_model(task)
        meta = prompt_manager.get_meta(task)
        provider_kwargs = model_registry.get_provider_kwargs(model)

        retry_response = await litellm.acompletion(
            model=model,
            messages=messages,
            max_tokens=meta.get("max_tokens", 800),
            temperature=0.1,
            response_format={"type": "json_object"},
            metadata={"session_id": session_id, "task": f"{task}_retry"},
            **provider_kwargs,
        )

        retry_raw = (retry_response.choices[0].message.content or "").strip()
        parsed_retry = parse_json_loose(retry_raw)

        if parsed_retry is not None:
            # Record cost for the retry call too
            cost_tracker.record(session_id, f"{task}_retry", retry_response)
            usage = getattr(retry_response, "usage", None)
            rate_limiter.record_tokens(session_id, getattr(usage, "total_tokens", 0) if usage else 0)
            return parsed_retry

        # Both attempts failed — return a safe error placeholder so pipeline continues
        return {
            "error": "parse_failed",
            "raw": retry_raw[:1000],
        }

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        session_id: str,
    ) -> dict:
        """
        Transcribes audio using Groq's Whisper model with word-level timestamps.

        Uses the Groq SDK directly (not LiteLLM) because LiteLLM does not support
        Groq's verbose_json response format with timestamp_granularities — a feature
        required for mapping spoken words to specific presentation slides.

        Args:
            audio_bytes: raw bytes of the recorded audio (WebM format)
            filename:    original filename for MIME type detection
            session_id:  used for rate limiting (transcription counts as one request)

        Returns:
            Dict with keys:
                full_text (str):  complete transcript
                words (list):     [{"word": str, "start": float, "end": float}]
                duration (float): audio duration in seconds
        """
        # Apply rate limiting even for transcription calls
        rate_limiter.check(session_id)

        model_name = model_registry.get_whisper_model()

        def _call_whisper():
            """Blocking Groq SDK call — run in thread pool to avoid blocking the event loop."""
            return self._get_groq().audio.transcriptions.create(
                file=(filename, audio_bytes, "audio/webm"),
                model=model_name,
                response_format="verbose_json",
                language="en",
                timestamp_granularities=["word"],
            )

        transcription = await asyncio.to_thread(_call_whisper)

        # Normalise response — Groq SDK returns either dicts or Pydantic objects
        # depending on SDK version, so we use a safe accessor
        def _attr(obj: Any, key: str, default: Any = None) -> Any:
            if obj is None:
                return default
            if isinstance(obj, dict):
                return obj.get(key, default)
            return getattr(obj, key, default)

        raw_words = _attr(transcription, "words") or []
        words: list[dict] = []
        for w in raw_words:
            try:
                words.append({
                    "word": str(_attr(w, "word", "")),
                    "start": float(_attr(w, "start", 0.0)),
                    "end": float(_attr(w, "end", 0.0)),
                })
            except (TypeError, ValueError):
                continue

        return {
            "full_text": str(_attr(transcription, "text", "") or ""),
            "words": words,
            "duration": float(_attr(transcription, "duration", 0.0) or 0.0),
        }


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    """
    Returns the shared LLMClient singleton.
    Initialised on first call; reused for the lifetime of the server process.

    Usage in services:
        from app.llm.client import get_llm_client
        result = await get_llm_client().chat("brief", user_msg, session_id)
    """
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
