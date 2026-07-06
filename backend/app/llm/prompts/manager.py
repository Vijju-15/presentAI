"""
app/llm/prompts/manager.py
--------------------------
FEATURE: Prompt Management

Loads YAML prompt templates from the templates/ directory and renders them
into LiteLLM-compatible message lists at request time.

Project role: Centralises all system prompts so they live in editable YAML
  files rather than scattered across Python service files. Change a prompt
  by editing its YAML template — the change is picked up on the next request
  (hot-reload) without restarting the server.

LiteLLM feature covered: Prompt Management
"""

import os
import time
import yaml
from pathlib import Path
from app.llm._config_loader import get_llm_config


class PromptManager:
    """
    Loads and caches YAML prompt templates.

    Each template file is a YAML file in the templates/ directory with this shape:
        name: <str>
        max_tokens: <int>
        temperature: <float>
        response_format: "text" | "json"
        system: |
          <system prompt text, may contain {variable_name} placeholders>

    Templates are cached in memory. If hot_reload is enabled in litellm_config.yaml,
    the file's modification time is checked on every render() call, and the cache
    is invalidated if the file changed — allowing prompt edits without server restart.
    """

    def __init__(self):
        # Cache: {template_name: {"data": dict, "mtime": float}}
        self._cache: dict[str, dict] = {}

    def _templates_dir(self) -> Path:
        """
        Resolves the templates directory path from litellm_config.yaml.
        Path is relative to the backend/ root (where uvicorn is launched).
        """
        cfg = get_llm_config()
        rel_path = cfg.get("prompts", {}).get("templates_dir", "app/llm/prompts/templates")
        # Resolve relative to CWD (backend/ when uvicorn starts)
        return Path(rel_path)

    def _hot_reload_enabled(self) -> bool:
        """Returns True if hot_reload is set in litellm_config.yaml."""
        cfg = get_llm_config()
        return bool(cfg.get("prompts", {}).get("hot_reload", True))

    def _load(self, template_name: str) -> dict:
        """
        Loads a YAML template file by name, with optional hot-reload caching.

        Args:
            template_name: filename without .yaml extension (e.g. "brief", "hod_persona")

        Returns:
            Parsed YAML dict with keys: name, max_tokens, temperature, response_format, system

        Raises:
            FileNotFoundError: if the template file does not exist
        """
        path = self._templates_dir() / f"{template_name}.yaml"
        if not path.exists():
            raise FileNotFoundError(
                f"Prompt template not found: {path}. "
                f"Available templates are .yaml files in {self._templates_dir()}"
            )

        current_mtime = path.stat().st_mtime
        cached = self._cache.get(template_name)

        # Return cached version if hot-reload is off, or file hasn't changed
        if cached and (not self._hot_reload_enabled() or cached["mtime"] == current_mtime):
            return cached["data"]

        # Load and cache
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self._cache[template_name] = {"data": data, "mtime": current_mtime}
        return data

    def get_meta(self, template_name: str) -> dict:
        """
        Returns the metadata fields of a template (max_tokens, temperature, response_format).
        Used by LLMClient to configure the LiteLLM call parameters.

        Args:
            template_name: e.g. "brief", "hod_persona", "panel_aggregator"

        Returns:
            dict with keys: max_tokens (int), temperature (float), response_format (str)
        """
        data = self._load(template_name)
        return {
            "max_tokens": data.get("max_tokens", 800),
            "temperature": data.get("temperature", 0.3),
            "response_format": data.get("response_format", "text"),
        }

    def render_system(self, template_name: str, **variables: str) -> str:
        """
        Renders the system prompt for a template, substituting any {variable_name}
        placeholders with the provided keyword arguments.

        Uses simple str.replace() per variable so that JSON schema blocks inside
        the prompt (which contain literal { and }) are not disturbed.

        Args:
            template_name: e.g. "hod_persona"
            **variables: key=value pairs to substitute into the prompt.
                         e.g. custom_instruction="Focus on delivery speed."

        Returns:
            Rendered system prompt string, ready to use as the "system" message content.

        Example:
            system_text = prompt_manager.render_system(
                "hod_persona",
                custom_instruction="Please emphasise grammar."
            )
        """
        data = self._load(template_name)
        system_text: str = data.get("system", "")

        # Safe substitution: replace only the exact {variable_name} patterns we know about.
        # This avoids corrupting JSON schema blocks in the prompt that use { and } literally.
        for key, value in variables.items():
            system_text = system_text.replace(f"{{{key}}}", str(value))

        return system_text

    def build_messages(self, template_name: str, user_message: str, **system_vars: str) -> list[dict]:
        """
        Builds a complete LiteLLM messages list: [system_message, user_message].

        Args:
            template_name: the YAML template to use for the system prompt
            user_message: the dynamic user-role content (constructed by calling service)
            **system_vars: variables to substitute into the system prompt template

        Returns:
            List of {"role": str, "content": str} dicts ready to pass to litellm.acompletion()
        """
        system_content = self.render_system(template_name, **system_vars)
        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_message},
        ]
