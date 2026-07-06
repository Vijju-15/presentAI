"""
app/main.py
-----------
FastAPI application entry point — creates the app, registers middleware,
mounts all API routers, and runs startup/shutdown lifecycle hooks.

Project role: The server's boot sequence. Everything that needs to be
  initialised once at startup (Detoxify model, LiteLLM observability callbacks,
  log directories) is done here in the lifespan context manager.

LiteLLM integration: The startup sequence now:
  1. Preloads the Detoxify model (existing)
  2. Registers LiteLLM observability callbacks so every acompletion() call
     is automatically logged to logs/llm_calls.jsonl
  3. Registers the /api/llm passthrough router for model inspection and testing
  4. Creates the logs/ directory if it doesn't exist
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.services.filter import preload_model
from app.llm.observability import init_observability
from app.api import upload, sessions, recording, evaluation, viva, feedback
from app.api import passthrough


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager — runs setup before serving requests
    and teardown after the server shuts down.

    Startup sequence:
      1. Create logs/ directory for LLM call logs and cost logs
      2. Preload Detoxify BERT model (avoids ~3s delay on first request)
      3. Register LiteLLM observability callbacks (on_success, on_failure)
    """
    # Step 1: Ensure logs directory exists
    Path("logs").mkdir(exist_ok=True)

    # Step 2: Preload Detoxify so the first user request doesn't pay the ~3s load cost
    print("[startup] Preloading Detoxify model...")
    preload_model()
    print("[startup] Detoxify ready.")

    # Step 3: Register LiteLLM success/failure callbacks for observability.
    # After this, every litellm.acompletion() call automatically triggers
    # on_success() or on_failure() in app/llm/observability.py.
    print("[startup] Registering LiteLLM observability callbacks...")
    init_observability()
    print("[startup] LiteLLM observability active → logs/llm_calls.jsonl")

    print("[startup] PresentAI ready.")
    yield

    print("[shutdown] bye")


app = FastAPI(
    title="PresentAI API",
    version="1.0.0",
    description="AI-powered presentation evaluator — FastAPI backend",
    lifespan=lifespan,
)

# ── CORS middleware ──────────────────────────────────────────────────────────
# Allow the Next.js frontend to call the API from localhost:3000 (dev).
# Add production URLs to CORS_ORIGINS in .env.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routers ──────────────────────────────────────────────────────────────
# Existing presentation evaluation pipeline routes
app.include_router(upload.router,          prefix="/api/upload",          tags=["upload"])
app.include_router(sessions.router,        prefix="/api/sessions",        tags=["sessions"])
app.include_router(recording.router,       prefix="/api/recording",       tags=["recording"])
app.include_router(evaluation.router,      prefix="/api/evaluation",      tags=["evaluation"])
app.include_router(viva.router,            prefix="/api/viva",            tags=["viva"])
app.include_router(feedback.router,        prefix="/api/feedback",        tags=["feedback"])

# LiteLLM pass-through endpoints — model inspection, cost tracking, health
app.include_router(passthrough.router,     prefix="/api/llm",             tags=["llm"])


# ── Health check endpoints ────────────────────────────────────────────────────
@app.get("/", tags=["health"])
async def root():
    """Basic service identification endpoint."""
    return {"service": "PresentAI", "version": "1.0.0", "status": "ok"}


@app.get("/health", tags=["health"])
async def health():
    """Minimal health check for load balancers / uptime monitors."""
    return {"status": "ok"}
