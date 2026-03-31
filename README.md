# AI Slide Editor

Chat with your slides. Upload a PowerPoint, discuss improvements with GPT-4o, and get back an edited `.pptx` — all through a web interface.

## How It Works

```
Upload .pptx ─→ Parse slide into scene graph
                        │
         ┌──────────────┘
         ▼
  Chat with GPT-4o           ← "Shorten the headline, align everything left,
  (design consultant)           remove the grey backgrounds"
         │
         ▼
  Translator Agent            ← Maps "the headline" → obj_0, quantifies
  (structured output)           "make it bigger" → set_font_size: 32
         │
         ▼
  Deterministic Executor      ← Applies actions to scene graph (no LLM)
         │
         ▼
  Internal Review Agent       ← Compares result vs conversation goals,
                                 auto-corrects once if needed
         │
         ▼
  PPTX Writer                 ← Writes changes back into the original file
         │
         ▼
  Download edited .pptx
```

**Core principle:** the LLM decides *what* to change; deterministic code decides *how* to change it.

## Architecture

### Backend (FastAPI + Python)

| File | Purpose |
|------|---------|
| `main.py` | FastAPI app — 17 endpoints (session-based + legacy stateless) |
| `schemas.py` | All Pydantic models: scene graph, actions, chat, diffs, review |
| `parser.py` | PPTX → SceneGraph (single slide) + reference deck style extraction |
| `llm.py` | Async OpenAI wrapper: streaming chat + structured action plan generation |
| `prompts.py` | System prompts for chat consultant, translator agent, review agent |
| `planner.py` | LLM-based plan generation with deterministic fallback |
| `executor.py` | Applies ActionPlan to SceneGraph — 8 action types, fully deterministic |
| `validator.py` | Bounds, forbidden colors, overlap, spacing, font consistency checks |
| `writer.py` | Scene graph diffs → modified PPTX via python-pptx |
| `diff.py` | Computes structured before/after diff between scene graphs |
| `review.py` | Internal review agent — compares result against conversation goals |
| `session.py` | In-memory session store with undo history and 1-hour TTL |

### Frontend (React + Vite + TypeScript)

| File | Purpose |
|------|---------|
| `App.tsx` | Root layout: header + two-panel split |
| `FileUpload.tsx` | Upload working deck + optional reference deck |
| `ChatPanel.tsx` | Chat interface with SSE streaming |
| `SlidePreview.tsx` | Visual preview of scene graph objects |
| `ActionPlanView.tsx` | Readable list of planned changes with "Apply" button |
| `DiffSummary.tsx` | Before/after table of all changes |

### Supported Action Types

| Action | Effect |
|--------|--------|
| `rewrite_text` | Replace text content |
| `set_fill_color` | Change fill color (hex RGB) |
| `align_left` | Set text alignment to left |
| `move_object` | Shift position by dx/dy |
| `set_font_size` | Change font size |
| `set_font_family` | Change typeface |
| `resize_object` | Change width/height |
| `delete_object` | Remove a shape |

### API Endpoints

**Session flow (LLM-powered):**
- `POST /sessions` — upload PPTX + optional reference, get session ID + scene graph
- `POST /sessions/{id}/chat` — SSE streaming chat with GPT-4o
- `POST /sessions/{id}/plan` — trigger translator agent → structured ActionPlan
- `POST /sessions/{id}/apply` — execute plan + review loop → updated scene graph + diff
- `POST /sessions/{id}/undo` — revert to previous state
- `GET /sessions/{id}/download` — download modified PPTX

**Legacy (deterministic, no LLM needed):**
- `POST /parse-slide` — upload PPTX, get scene graph JSON
- `POST /plan-edits` — instruction string → deterministic action plan
- `POST /apply-edits` — apply action plan to scene graph

## Setup

### Prerequisites

- Python 3.9+
- Node.js 18+ and npm
- An OpenAI API key (for chat/LLM features)

### Install

```bash
git clone https://github.com/StrgFJojo/ai-slide-editor.git
cd ai-slide-editor

# Backend
python3 -m pip install -r requirements.txt

# Frontend
cd frontend
npm install
cd ..
```

### Run

```bash
# Terminal 1 — backend
export OPENAI_API_KEY=sk-your-key-here
python3 -m uvicorn ai_slide_editor.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser.

The upload/parse/preview and legacy endpoints work without an API key.
Chat, plan generation, and the review agent require `OPENAI_API_KEY`.

## Status & Next Steps

### What's built
- Full session-based backend with LLM chat, plan generation, execution, review, and PPTX export
- React frontend with chat, preview, action plan view, and diff display
- Reference deck style extraction
- Undo support
- CORS enabled for local dev

### Not yet done
- Persistent storage (sessions are in-memory only)
- Slide thumbnail rendering (preview uses div-based approximation)
- Some validators defined but not wired into the main pipeline (`validate_minimum_spacing`, `validate_font_consistency`, `validate_color_consistency`)
- Full multi-slide editing
- SmartArt / complex chart / deep table support
