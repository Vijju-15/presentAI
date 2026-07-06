"""
app/llm/prompts/__init__.py
---------------------------
Exposes the PromptManager singleton for use across the codebase.

Project role: Makes prompt management importable as a clean module so
  any service can call `from app.llm.prompts import prompt_manager` and
  render a prompt template without knowing about YAML file paths.
"""

from app.llm.prompts.manager import PromptManager

# Module-level singleton — initialised once, reused across all requests.
prompt_manager = PromptManager()

__all__ = ["prompt_manager", "PromptManager"]
