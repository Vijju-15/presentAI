from pydantic import BaseModel, Field
from typing import Literal, Optional, Any


# ── Sessions ────────────────────────────────────────────────
class SessionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


class SessionTitleUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)


class SessionStatus(BaseModel):
    id: str
    status: str
    slide_count: Optional[int] = None
    personas_selected: list[str] = []


# ── Personas ────────────────────────────────────────────────
PersonaName = Literal["hod", "class_teacher", "subject_teacher"]


class PersonaConfigItem(BaseModel):
    persona: PersonaName
    custom_instruction: Optional[str] = ""


class PersonaConfigRequest(BaseModel):
    personas: list[PersonaName] = Field(..., min_length=1, max_length=3)
    configs: list[PersonaConfigItem] = []


class PersonaConfigResult(BaseModel):
    persona: PersonaName
    was_filtered: bool
    toxicity_score: float
    stored_text: str


# ── Recording ───────────────────────────────────────────────
class SlideTimeEntry(BaseModel):
    slide: int
    start_seconds: float


# ── Feedback ────────────────────────────────────────────────
class FeedbackCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=200)
    rating: int = Field(..., ge=1, le=5)
    message: str = Field(..., min_length=1, max_length=4000)


# ── Generic ─────────────────────────────────────────────────
class OkResponse(BaseModel):
    ok: bool = True
    detail: Optional[str] = None


class WhateverDict(BaseModel):
    data: dict[str, Any] = {}
