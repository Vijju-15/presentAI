"""
app/llm/model_access.py
-----------------------
FEATURE: Model Access

Provides a central model registry that maps task names to LLM model identifiers.
All model assignments come from litellm_config.yaml — no model names are hardcoded
anywhere in the service layer.

Project role: Decouples "which task uses which model" from service business logic.
  To swap models, edit litellm_config.yaml. No Python code changes needed.
  Model names follow LiteLLM's provider/model format: "groq/llama-3.3-70b-versatile",
  "anthropic/claude-3-haiku-20240307", "openai/gpt-4o", etc.

LiteLLM feature covered: Model Access
"""

from app.llm._config_loader import get_llm_config


class ModelRegistry:
    """
    Runtime model registry loaded from litellm_config.yaml.

    Usage:
        from app.llm.model_access import model_registry
        model = model_registry.get_model("brief")   # → "groq/llama-3.3-70b-versatile"
    """

    def get_model(self, task: str) -> str:
        """
        Returns the LiteLLM model string configured for a specific task.

        Falls back to the configured fallback model if the task has no specific
        entry, and raises ValueError only if neither task nor fallback is defined.

        Args:
            task: task name matching a key under models.tasks in litellm_config.yaml
                  e.g. "brief", "hod_persona", "panel_aggregator", "recommendations"

        Returns:
            LiteLLM-format model string, e.g. "groq/llama-3.3-70b-versatile"
        """
        cfg = get_llm_config()
        models_cfg = cfg.get("models", {})
        tasks_cfg = models_cfg.get("tasks", {})

        if task in tasks_cfg:
            return tasks_cfg[task]

        fallback = models_cfg.get("fallback")
        if fallback:
            return fallback

        raise ValueError(
            f"No model configured for task '{task}' and no fallback model defined "
            f"in litellm_config.yaml. Add an entry under models.tasks.{task} or set models.fallback."
        )

    def get_whisper_model(self) -> str:
        """
        Returns the Whisper model name for audio transcription.
        This is a plain model name (not provider-prefixed) used directly with the Groq SDK.

        Returns:
            Whisper model name string, e.g. "whisper-large-v3"
        """
        cfg = get_llm_config()
        return cfg.get("models", {}).get("whisper", "whisper-large-v3")

    def list_models(self) -> dict:
        """
        Returns all model assignments from litellm_config.yaml.
        Used by the /api/llm/models pass-through endpoint for inspection.

        Returns:
            Dict with keys: tasks (per-task models), fallback, whisper
        """
        cfg = get_llm_config()
        return cfg.get("models", {})

    def get_provider_kwargs(self, model: str) -> dict:
        """
        Returns extra litellm.acompletion() kwargs for models that need a custom
        api_base or api_key (e.g. NVIDIA NIM uses an OpenAI-compatible endpoint).

        Reads from the provider_overrides section of litellm_config.yaml.

        Args:
            model: LiteLLM model string, e.g. "openai/meta/llama-3.3-70b-instruct"

        Returns:
            Dict with zero or more of: api_base, api_key
        """
        import os
        cfg = get_llm_config()
        overrides = cfg.get("provider_overrides", {})
        override = overrides.get(model, {})
        kwargs: dict = {}
        if "api_base" in override:
            kwargs["api_base"] = override["api_base"]
        if "api_key_env" in override:
            kwargs["api_key"] = os.environ.get(override["api_key_env"], "")
        return kwargs

    def set_model(self, task: str, model: str) -> None:
        """
        Overrides the model for a task at runtime (in-memory only, not persisted).
        Useful for testing or temporary switches without editing the YAML file.
        The override lasts until the server restarts or another call to set_model().

        Args:
            task:  task name to override (e.g. "brief")
            model: LiteLLM model string (e.g. "anthropic/claude-3-haiku-20240307")
        """
        from app.llm._config_loader import _config_cache  # noqa: PLC0415
        cfg = get_llm_config()
        cfg.setdefault("models", {}).setdefault("tasks", {})[task] = model


# Module-level singleton — import this, not the class directly.
model_registry = ModelRegistry()
