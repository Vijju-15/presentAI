"""
app/llm/_config_loader.py
-------------------------
Internal utility: loads and caches litellm_config.yaml.

Project role: Single source of truth for reading the master LiteLLM config file.
  All llm/ modules import get_llm_config() from here so the YAML is parsed only
  once per process and all modules see the same configuration object.
"""

import os
import yaml
from pathlib import Path

_config_cache: dict | None = None
_CONFIG_PATH = Path("app/config/litellm_config.yaml")


def get_llm_config() -> dict:
    """
    Returns the parsed litellm_config.yaml as a dict. Loaded once and cached.

    Path is resolved relative to the backend/ directory (where uvicorn runs).
    Environment variable references like ${GROQ_API_KEY} are expanded using
    os.environ at load time.

    Returns:
        Full config dict from litellm_config.yaml
    """
    global _config_cache
    if _config_cache is not None:
        return _config_cache

    config_path = _CONFIG_PATH
    if not config_path.exists():
        raise FileNotFoundError(
            f"litellm_config.yaml not found at {config_path.absolute()}. "
            "Ensure you are running uvicorn from the backend/ directory."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        raw = f.read()

    # Expand ${ENV_VAR} references using os.environ
    expanded = os.path.expandvars(raw)
    _config_cache = yaml.safe_load(expanded)
    return _config_cache


def reload_config() -> dict:
    """
    Forces a reload of litellm_config.yaml, discarding the cache.
    Useful for tests or admin-triggered config reloads.

    Returns:
        Freshly parsed config dict
    """
    global _config_cache
    _config_cache = None
    return get_llm_config()
