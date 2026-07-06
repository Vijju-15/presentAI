# PresentAI — Project Summary

> AI-powered presentation evaluator for university students. Upload your slides, narrate them, and get structured feedback from three independent AI evaluator personas.

---

## Table of Contents

1. [Main Idea](#1-main-idea)
2. [Phase 1 — What We Built](#2-phase-1--what-we-built)
3. [System Architecture](#3-system-architecture)
4. [End-to-End Flow](#4-end-to-end-flow)
5. [Tech Stack](#5-tech-stack)
6. [Models & Algorithms](#6-models--algorithms)
7. [Three AI Personas](#7-three-ai-personas)
8. [Evaluation Scoring Model](#8-evaluation-scoring-model)
9. [Database Schema](#9-database-schema)
10. [API Endpoints](#10-api-endpoints)
11. [Current Status & Results](#11-current-status--results)
12. [Phase 2 — What's Next](#12-phase-2--whats-next)

---

## 1. Main Idea

### Problem

University students have no reliable way to rehearse and get structured feedback on their presentations before standing in front of a real audience. Practice in front of a mirror tells you nothing. Asking a friend gives biased, vague feedback. Hiring a coach is expensive.

### Solution

**PresentAI** simulates a real evaluation panel. A student uploads their presentation, narrates it slide-by-slide into a microphone, and receives a detailed report from three distinct AI evaluators — each with a different perspective, scoring style, and area of emphasis — followed by a synthesized panel verdict and concrete slide-level content recommendations.

### Who It's For

University/college students preparing presentations for internal reviews, project demos, viva voces, or graded presentations.

### Core Value Proposition

| What you get | Why it matters |
|---|---|
| Three independent AI evaluators | Reduces single-model bias; gives multiple perspectives |
| Panel moderator synthesis | Highlights consensus and resolves disagreements |
| Slide-by-slide scoring | Pinpoints which slides are weak, not just overall |
| KEEP / IMPROVE / REMOVE / ADD annotations | Actionable, structural content feedback |
| Voice-first input | Evaluates delivery, not just written text |
| Sub-60-second evaluation | Fast enough to iterate multiple times |

---

## 2. Phase 1 — What We Built

Phase 1 is a complete, production-configured V1 implementation of the full PresentAI pipeline.

### Backend Features (FastAPI)

- **File upload & parsing** — accepts `.pptx` (python-pptx) and `.pdf` (PyMuPDF); extracts slide titles and bullet content
- **User authentication** — Supabase JWT-based; all endpoints protected via `Authorization` header
- **Session management** — create, list, and track sessions; enforces 5 sessions/day per user; 13 distinct session status states
- **Presentation brief generation** — Groq LLM analyzes slide content and produces a 350-400 token summary covering topic, depth, themes, audience, and gaps
- **Toxicity filtering** — Detoxify BERT model checks custom persona instructions before they reach the LLM; blocks if any dimension score exceeds 0.6
- **Audio transcription** — Groq Whisper transcribes narration audio with word-level timestamps
- **Slide-level transcript mapping** — maps each word to the correct slide using recorded slide-switch timestamps (time log)
- **Three-persona evaluation** — each persona independently scores 5 dimensions per slide + overall; runs concurrently via `asyncio.gather`
- **Panel moderator synthesis** — aggregates all three persona reports into a single justified verdict
- **Slide recommendations** — generates KEEP / IMPROVE / REMOVE / ADD annotations per slide; limited to 5-7 most impactful items

### Frontend Features (Next.js 14)

| Page | What it does |
|---|---|
| Landing page | Hero, feature cards, persona descriptions, particle background |
| Auth page | Supabase sign-up / log-in with JWT management |
| Dashboard | Lists all sessions with status badges; create new session |
| Upload page | Drag-and-drop PPTX/PDF uploader with progress feedback |
| Persona selection page | Select HOD / Class Teacher / Subject Expert; optional custom instructions per persona |
| Live presentation page | Slide viewer + real-time audio waveform + recording controls + slide-switch time logging |
| Processing page | Step-by-step progress stepper; polls session status every 2.2 s |
| Report page | Tabbed interface — one tab per persona + panel + recommendations; radar charts + accordion slide feedback |

### UI Components Built

- `PersonaCard` — selectable card with icon, description, glow effect
- `ScoreRadar` — Recharts radar chart plotting 5 evaluation dimensions
- `AnnotationBlock` — color-coded KEEP / IMPROVE / REMOVE / ADD blocks
- `SlideViewer` — displays slide title + bullet points
- `WaveformCanvas` — HTML5 Canvas real-time audio frequency visualization
- `Stepper` — labeled progress stepper with step timing
- `ParticleBackground` — Three.js particle system with mouse interaction
- `ProtectedRoute` — authentication guard; redirects unauthenticated users

### Infrastructure

- Supabase PostgreSQL — 9-table relational schema with RLS policies
- Supabase Storage — three buckets: `presentations`, `audio`, `slide-images`
- Supabase Auth — email/password with JWT; auto-creates user profile on signup
- Conda environment (`presentai`, Python 3.11) for backend
- PowerShell startup script (`run_backend.ps1`)

---

## 3. System Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    FRONTEND (Next.js 14)                  │
│  Landing → Auth → Dashboard → Upload → Personas →        │
│  Present → Processing → Report                           │
│                                                           │
│  Zustand store  │  Supabase JS SDK  │  Recharts/Three.js │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP/REST (JWT)
                         ▼
┌─────────────────────────────────────────────────────────┐
│                  BACKEND (FastAPI / Python 3.11)          │
│                                                           │
│  Routers: upload │ sessions │ recording │ evaluation │    │
│           recommendations                                │
│                                                           │
│  Services:                                                │
│    parser.py       → PPTX / PDF slide extraction         │
│    filter.py       → Detoxify toxicity check             │
│    brief.py        → Groq LLM brief generation           │
│    transcription.py→ Groq Whisper + time mapping         │
│    agents/         → LangGraph-style multi-agent eval     │
│      personas.py   → HOD / Class Teacher / Subject Exp.  │
│      aggregator.py → Panel moderator synthesis           │
│      graph.py      → asyncio.gather orchestration        │
│    recommend.py    → KEEP/IMPROVE/REMOVE/ADD gen.        │
└──────────┬────────────────────────┬───────────────────┘
           │                        │
           ▼                        ▼
┌─────────────────┐     ┌────────────────────────────────┐
│  Supabase       │     │  Groq Cloud API                │
│  ─ PostgreSQL   │     │  ─ Llama 3.3 70B Versatile     │
│  ─ Auth (JWT)   │     │    (LLM evaluator)             │
│  ─ Storage      │     │  ─ Whisper Large V3            │
│    (files,audio)│     │    (Speech-to-Text)            │
└─────────────────┘     └────────────────────────────────┘
         +
┌─────────────────┐
│  Detoxify       │
│  (local BERT)   │
│  runs in-process│
└─────────────────┘
```

---

## 4. End-to-End Flow

```
[Student]
    │
    ├── 1. Upload PPTX / PDF
    │       → Backend parses slides (titles + bullets)
    │       → Slides stored in Supabase (table: slides)
    │
    ├── 2. Select Personas (HOD / Class Teacher / Subject Expert)
    │       → Optional custom instructions per persona
    │       → Detoxify BERT filters instructions (threshold 0.6)
    │       → Configs saved to persona_configs table
    │
    ├── 3. Generate Presentation Brief
    │       → Groq Llama 3.3 70B reads all slide content
    │       → 350-400 token summary: topic, depth, themes, gaps
    │       → Stored in presentation_briefs table
    │
    ├── 4. Live Presentation Mode
    │       → Student narrates each slide into mic
    │       → Frontend records audio + logs slide-switch timestamps
    │       → Click "Finish" → audio + time log uploaded to backend
    │
    ├── 5. Transcription
    │       → Groq Whisper Large V3 transcribes full audio
    │       → Word-level timestamps returned
    │       → Words mapped to slides using time log boundaries
    │       → Per-slide transcripts stored in slide_transcripts table
    │
    ├── 6. Parallel Persona Evaluation (asyncio.gather)
    │       ├── HOD evaluates all slides concurrently
    │       ├── Class Teacher evaluates all slides concurrently
    │       └── Subject Expert evaluates all slides concurrently
    │               → Each scores 5 dimensions per slide (1-10)
    │               → Each produces per-slide comments, questions, strengths/weaknesses
    │
    ├── 7. Panel Moderator Synthesis
    │       → Reads all three persona reports
    │       → Identifies consensus findings + documents disagreements
    │       → Produces single justified panel verdict
    │
    ├── 8. Slide Recommendations
    │       → Combines persona weaknesses + slide content
    │       → Generates KEEP / IMPROVE / REMOVE / ADD annotations per slide
    │
    └── 9. Report Rendered
            → Tabbed UI: HOD | Class Teacher | Subject Expert | Panel | Recommendations
            → Radar charts, accordion slide feedback, annotation blocks
```

---

## 5. Tech Stack

### Frontend

| Technology | Version | Purpose |
|---|---|---|
| Next.js | 14.2.5 | React framework (App Router) |
| React | 18.3.1 | UI library |
| TypeScript / JSX | — | Component development |
| Tailwind CSS | 3.4.10 | Utility-first styling |
| Three.js | 0.167.1 | 3D particle background |
| React Three Fiber | — | Three.js React bindings |
| Framer Motion | 11.3.28 | Component animations |
| Anime.js | 3.2.2 | Hero text animations |
| Recharts | 2.12.7 | Radar score charts |
| Zustand | 4.5.5 | Global state management |
| Supabase JS | 2.45.4 | Auth + Storage client |
| React Dropzone | 14.2.3 | Drag-and-drop file upload |
| Lucide React | 0.441.0 | Icon library |

### Backend

| Technology | Version | Purpose |
|---|---|---|
| FastAPI | latest | REST API framework |
| Python | 3.11 | Runtime (via Conda) |
| Uvicorn | latest | ASGI server |
| Pydantic | v2 | Data validation + settings |
| Groq SDK | latest | LLM + Whisper API client |
| LangGraph | latest | Agent orchestration framework |
| LangChain Core | latest | Chain/prompt utilities |
| python-pptx | latest | PowerPoint parsing |
| PyMuPDF (fitz) | latest | PDF text extraction |
| Detoxify | latest | BERT toxicity classifier |
| PyTorch | latest (CPU) | Required by Detoxify |
| Supabase Python | latest | Database + Storage SDK |
| PyJWT | latest | JWT validation |
| httpx | latest | Async HTTP client |
| python-dotenv | latest | .env loading |

### Database & Storage

| Service | Technology | Usage |
|---|---|---|
| Supabase | PostgreSQL | Relational data (9 tables) |
| Supabase Auth | GoTrue (JWT) | User authentication |
| Supabase Storage | S3-compatible | Presentations, audio, slide images |
| RLS (Row Level Security) | Postgres policies | Per-user data isolation |

---

## 6. Models & Algorithms

### LLM — Groq Llama 3.3 70B Versatile

Used for all generative AI tasks:

| Task | Token Limit | What it produces |
|---|---|---|
| Presentation Brief | 450 tokens | Topic, depth, themes, audience, gaps |
| HOD Evaluation | 1200 tokens | Scores + commentary for all slides |
| Class Teacher Evaluation | 1200 tokens | Scores + commentary for all slides |
| Subject Expert Evaluation | 1200 tokens | Scores + commentary for all slides |
| Panel Synthesis | 1500 tokens | Consensus verdict + disagreement resolution |
| Slide Recommendations | ~800 tokens | KEEP/IMPROVE/REMOVE/ADD per slide |

**Why Groq?** Fastest LLM inference available (sub-second TTFT). One API key covers both LLM + Whisper. Free tier: 14,400 requests/day, 500k tokens/min.

---

### Speech-to-Text — Groq Whisper Large V3

- **Model:** `whisper-large-v3`
- **Response format:** `verbose_json` — returns full transcript plus word-level timestamps for every word
- **Algorithm (slide mapping):**
  1. Student presses "Next Slide" → frontend logs `{slide_number, timestamp}` pairs (time log)
  2. After transcription, backend iterates each word's `start` time
  3. Each word is assigned to the slide whose time window contains it (with ±0.5s buffer)
  4. Words per slide are concatenated into `slide_transcripts` table rows

---

### Toxicity Filtering — Detoxify (BERT-based)

- **Model:** `unbiased` checkpoint (multilingual BERT)
- **Preloaded** at FastAPI startup to eliminate cold-start latency (~3s initial load)
- **Dimensions scored:** `toxicity`, `severe_toxicity`, `obscene`, `threat`, `insult`, `identity_attack`
- **Threshold:** `max(all dimension scores) > 0.6` → instruction rejected
- **Applied to:** custom persona instructions entered by the student before they reach the LLM

---

### Multi-Agent Orchestration — asyncio.gather

- Three persona evaluators run **in parallel** using Python's `asyncio.gather()`
- Each persona receives: slide content, per-slide transcript, presentation brief, optional custom instruction
- All three complete, then the Panel Moderator runs sequentially on their combined output
- LangGraph is included as a dependency for future graph-based orchestration in V2

---

### Evaluation Algorithm

Each persona follows a structured output schema (JSON):

```
{
  "slide_evaluations": [
    {
      "slide_number": int,
      "scores": {
        "communication_clarity": float (1-10),
        "grammar_language": float (1-10),
        "confidence": float (1-10),
        "logical_flow": float (1-10),
        "content_depth": float (1-10)
      },
      "comment": string,
      "questions": [string],
      "strengths": [string],
      "weaknesses": [string]
    }
  ],
  "overall_scores": { ...same 5 dimensions... },
  "overall_summary": string,
  "overall_strengths": [string],
  "overall_weaknesses": [string]
}
```

Panel Moderator output adds:

```
{
  "consensus_findings": [string],
  "disagreements": [{ "topic": string, "resolution": string }],
  "final_scores": { ...5 dimensions... },
  "panel_summary": string,
  "critical_improvement": string,
  "hidden_strength": string
}
```

---

## 7. Three AI Personas

Each persona has a distinct system prompt that shapes its evaluation priorities and scoring style.

### HOD (Head of Department)

> Evaluates presentations from a departmental leadership perspective.

- **Focus:** Communication clarity, professional delivery, logical flow, presentation confidence
- **Strict on:** Overall delivery quality and how well the student commands the room
- **Lenient on:** Deep technical accuracy (leaves that to Subject Expert)
- **Tone:** Formal, high-level, concerned with impression and structure

---

### Class Teacher

> Evaluates from the perspective of the instructor who taught the course.

- **Focus:** Concept understanding, slide structure, use of examples, domain terminology
- **Balanced:** Weighs both delivery and content equally
- **Strict on:** Whether the student actually understands what they're saying
- **Tone:** Constructive and pedagogical; looks for learning evidence

---

### Subject Expert

> Evaluates from a deep domain knowledge perspective.

- **Focus:** Technical accuracy, depth of knowledge, critical thinking, correctness of claims
- **Strict on:** Technical errors, missed nuance, oversimplification
- **Lenient on:** Delivery polish (prioritizes content over form)
- **Tone:** Rigorous and precise; expects domain correctness

---

### Panel Moderator

> Not a fourth evaluator — synthesizes the three persona reports.

- Identifies what all three agree on (consensus)
- Flags and resolves what they disagree on
- Produces a single final score per dimension
- Highlights: one **critical improvement** and one **hidden strength**

---

## 8. Evaluation Scoring Model

### 5 Scoring Dimensions (each 1–10)

| Dimension | What it measures |
|---|---|
| **Communication / Clarity** | How clearly ideas are explained; whether the audience would follow |
| **Grammar / Language** | Correctness and fluency of spoken language |
| **Confidence** | Delivery confidence, pacing, lack of hesitation |
| **Logical Flow** | Whether slides and narration build on each other coherently |
| **Content Depth** | Depth and completeness of technical/conceptual content |

### Scoring Levels

| Score | Meaning |
|---|---|
| 1–3 | Poor — significant issues |
| 4–5 | Below average — needs improvement |
| 6–7 | Adequate — meets basic expectations |
| 8–9 | Good — above average |
| 10 | Excellent — professional quality |

### Visualization

Each persona's scores are rendered as a **radar (spider) chart** using Recharts, with all 5 dimensions on the axes. The panel verdict shows a final consolidated radar.

---

## 9. Database Schema

9 tables in Supabase PostgreSQL with Row Level Security enabled on all tables.

```
auth.users  (Supabase managed)
    └─► profiles           (id, email, full_name, created_at)
              └─► sessions (id, user_id, title, file_url, file_type,
                            slide_count, personas_selected[], status,
                            created_at, completed_at)
                    ├─► slides              (id, session_id, slide_number,
                    │                        title, content JSONB, image_url)
                    ├─► presentation_briefs (id, session_id, brief_text,
                    │                        token_count)
                    ├─► persona_configs     (id, session_id, persona,
                    │                        custom_instruction,
                    │                        toxicity_score, was_filtered)
                    ├─► recordings         (id, session_id, audio_url,
                    │                        slide_time_log JSONB,
                    │                        full_transcript,
                    │                        transcript_words JSONB,
                    │                        duration_seconds)
                    ├─► slide_transcripts  (id, session_id, slide_id,
                    │                        slide_number, transcript_text,
                    │                        word_count)
                    ├─► evaluations        (id, session_id, persona,
                    │                        report JSONB, token_count)
                    └─► recommendations    (id, session_id, slide_number,
                                            annotations JSONB)
```

**Session status lifecycle:**

```
uploading → parsing → selecting → briefing → presenting
→ transcribing → evaluating → complete
                                      └── error (any stage)
```

**Supabase Storage buckets:**
- `presentations` — uploaded PPTX / PDF files
- `audio` — narration audio (WebM)
- `slide-images` — reserved for V2 slide PNG rendering

---

## 10. API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/upload/pptx-or-pdf` | Upload and parse presentation file |
| `POST` | `/api/sessions` | Create a new session |
| `GET` | `/api/sessions` | List all user sessions |
| `GET` | `/api/sessions/{id}` | Get session details + slides |
| `GET` | `/api/sessions/{id}/status` | Poll current session status |
| `POST` | `/api/sessions/{id}/persona-config` | Save persona selections + instructions |
| `POST` | `/api/sessions/{id}/brief` | Trigger presentation brief generation |
| `POST` | `/api/recording/upload` | Upload audio + time log; trigger transcription |
| `POST` | `/api/evaluation/run/{id}` | Trigger full evaluation pipeline |
| `GET` | `/api/recommendations/{id}` | Fetch slide-level annotations |

All endpoints require `Authorization: Bearer <supabase_jwt>` header.

---

## 11. Current Status & Results

### Phase 1 Status: ✅ Implementation Complete

| Component | Status |
|---|---|
| FastAPI backend | ✅ Implemented |
| Next.js 14 frontend | ✅ Implemented |
| Supabase schema (9 tables) | ✅ Ready to deploy |
| Groq LLM integration | ✅ Configured |
| Groq Whisper integration | ✅ Configured |
| Detoxify toxicity filter | ✅ Implemented |
| Three-persona evaluation pipeline | ✅ Implemented |
| Panel moderator synthesis | ✅ Implemented |
| Slide recommendations | ✅ Implemented |
| Radar chart visualizations | ✅ Implemented |
| Audio waveform visualization | ✅ Implemented |
| Authentication & session management | ✅ Implemented |
| Environment variables | ✅ Configured |
| Automated test suite | ❌ Not yet built |
| Production deployment | ❌ Not yet configured |
| Performance benchmarks | ❌ Not yet measured |
| Sample evaluation results | ❌ Not yet collected |

### What's Configured

- Groq API key active (`llama-3.3-70b-versatile`, `whisper-large-v3`)
- Supabase project linked (database URL + service key + anon key)
- Frontend `.env.local` pointing to `http://localhost:8000`
- Backend CORS allowing `http://localhost:3000`
- Conda environment `presentai` (Python 3.11) + all pip dependencies
- `npm install` complete for frontend

### Known Limitations in V1

- No slide image rendering (only text extracted from slides)
- No export of annotated presentation files
- 5 sessions/day hard limit per user
- Max 30 slides per presentation
- Audio max 60 minutes
- No re-evaluation (must create new session to redo)

---

## 12. Phase 2 — What's Next

| Feature | Description |
|---|---|
| **Slide image rendering** | Convert PPTX slides to PNG via LibreOffice (field already in schema) |
| **Automated test suite** | Unit tests for services; integration tests for full pipeline |
| **Performance benchmarks** | Measure end-to-end evaluation time, token usage, Whisper accuracy |
| **Export annotated PPTX** | Download slides with inline KEEP/IMPROVE/REMOVE/ADD comments |
| **Team review mode** | Multiple students, shared session |
| **More persona types** | Industry mentor, investor pitch evaluator, public speaking coach |
| **Session limit increase** | Expand beyond 5/day for verified users |
| **Production deployment** | Docker + cloud hosting + CI/CD pipeline |
| **Evaluation quality metrics** | Collect ground truth feedback to measure LLM evaluation accuracy |

---

*Generated: 2026-06-22 | Project: PresentAI V1 | Stack: Next.js 14 + FastAPI + Groq + Supabase*
