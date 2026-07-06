"""
app/core/config.py
------------------
Application-wide settings loaded from the .env file.

Project role: Single source of truth for all environment variable configuration.
  All other modules import `settings` from here instead of reading os.environ
  directly, so environment variable names are defined in one place.

LiteLLM integration: The LiteLLM config file path (LITELLM_CONFIG_PATH) is
  defined here so it can be overridden via environment variable for different
  environments (dev/staging/prod). Model names and API keys are managed in
  litellm_config.yaml — settings here only provides the path to that file and
  the raw GROQ_API_KEY needed by the Groq SDK for Whisper transcription.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Pydantic Settings class — reads values from .env file automatically.
    Add a new environment variable by adding a field here and updating .env.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",       # silently ignore unknown .env keys
    )

    # ── Groq API (kept here for Whisper transcription via Groq SDK directly) ──
    GROQ_API_KEY: str
    # Legacy fields retained so old code that reads settings.GROQ_LLM_MODEL still works.
    # Actual model routing is now managed in app/config/litellm_config.yaml.
    GROQ_LLM_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_WHISPER_MODEL: str = "whisper-large-v3"

    # ── Optional additional LLM provider keys (used by LiteLLM automatically) ──
    # Add to .env when you have them; LiteLLM picks them up via litellm_config.yaml.
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""

    # ── LiteLLM config path ──
    # Path to litellm_config.yaml, relative to backend/ (where uvicorn runs).
    # Override with LITELLM_CONFIG_PATH=... in .env if you move the file.
    LITELLM_CONFIG_PATH: str = "app/config/litellm_config.yaml"

    # ── Supabase ──
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: str
    SUPABASE_ANON_KEY: str
    SUPABASE_STORAGE_BUCKET_PRESENTATIONS: str = "presentations"
    SUPABASE_STORAGE_BUCKET_AUDIO: str = "audio"
    SUPABASE_STORAGE_BUCKET_SLIDES: str = "slide-images"

    # ── Application limits ──
    MAX_SLIDES: int = 20                  # max slides per uploaded file
    MAX_AUDIO_DURATION_SECONDS: int = 3600  # 1 hour maximum recording
    MAX_SESSIONS_PER_DAY: int = 5         # per-user session creation limit

    # ── Token limits (kept for compatibility; YAML templates now own these) ──
    BRIEF_MAX_TOKENS: int = 450
    EVAL_MAX_TOKENS: int = 1200
    PANEL_MAX_TOKENS: int = 1500

    # ── CORS ──
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        """
        Parses the comma-separated CORS_ORIGINS string into a list.
        e.g. "http://localhost:3000,https://presentai.app" → ["http://localhost:3000", "https://presentai.app"]
        """
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
