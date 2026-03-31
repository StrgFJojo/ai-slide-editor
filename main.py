"""
FastAPI application with two API surfaces:

  Legacy endpoints  – /parse-slide, /plan-edits, /apply-edits
  Session endpoints – /sessions, /sessions/{id}/chat, etc.
"""

from __future__ import annotations

import asyncio
import logging
from io import BytesIO
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from pydantic import ValidationError as PydanticValidationError

from .schemas import (
    ApplyEditsRequest,
    ApplyEditsResponse,
    ApplyPlanResponse,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ChatRole,
    CreateSessionResponse,
    GeneratePlanResponse,
    ParseSlideResponse,
    PlanEditsRequest,
    PlanEditsResponse,
)
from .parser import parse_slide_from_pptx, extract_reference_style
from .planner import plan_edits_deterministic, generate_plan_from_chat
from .executor import apply_action_plan
from .diff import compute_diff
from .writer import apply_to_pptx
from .review import review_result
from .session import store, Session
from .validator import ValidationError as SceneValidationError
from .prompts import build_chat_system_prompt
from .llm import chat_stream

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="AI Slide Editor", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    await store.start_cleanup_loop()


@app.on_event("shutdown")
async def _shutdown() -> None:
    await store.stop_cleanup_loop()


# ---------------------------------------------------------------------------
# Static frontend
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def serve_frontend():
    index = _STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index, media_type="text/html")
    return JSONResponse({"detail": "Frontend not built yet."}, status_code=404)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PPTX_TYPES = {
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/octet-stream",
}


async def _read_pptx(file: UploadFile) -> bytes:
    if file.content_type not in _PPTX_TYPES:
        raise HTTPException(400, "Invalid file type. Upload a .pptx file.")
    return await file.read()


def _get_session(session_id: str) -> Session:
    session = store.get(session_id)
    if session is None:
        raise HTTPException(404, f"Session {session_id} not found or expired.")
    return session


# ---------------------------------------------------------------------------
# Legacy endpoints (stateless, deterministic)
# ---------------------------------------------------------------------------

@app.post("/parse-slide", response_model=ParseSlideResponse, tags=["legacy"])
async def parse_slide_legacy(
    pptx_file: UploadFile = File(...),
    slide_index: int = 0,
):
    data = await _read_pptx(pptx_file)
    try:
        scene_graph = parse_slide_from_pptx(data, slide_index=slide_index)
    except IndexError as exc:
        raise HTTPException(400, str(exc))
    return ParseSlideResponse(scene_graph=scene_graph)


@app.post("/plan-edits", response_model=PlanEditsResponse, tags=["legacy"])
async def plan_edits_legacy(request: PlanEditsRequest):
    try:
        return plan_edits_deterministic(request)
    except (SceneValidationError, PydanticValidationError) as exc:
        raise HTTPException(400, str(exc))


@app.post("/apply-edits", response_model=ApplyEditsResponse, tags=["legacy"])
async def apply_edits_legacy(request: ApplyEditsRequest):
    try:
        updated = apply_action_plan(request.scene_graph, request.action_plan)
    except SceneValidationError as exc:
        raise HTTPException(400, str(exc))
    return ApplyEditsResponse(updated_scene_graph=updated)


# ---------------------------------------------------------------------------
# Session endpoints
# ---------------------------------------------------------------------------

@app.post("/sessions", response_model=CreateSessionResponse, tags=["sessions"])
async def create_session(
    pptx_file: UploadFile = File(...),
    reference_file: Optional[UploadFile] = File(default=None),
    slide_index: int = Form(default=0),
):
    """Upload a PPTX (and optional reference deck) to start an editing session."""
    pptx_bytes = await _read_pptx(pptx_file)
    try:
        scene_graph = parse_slide_from_pptx(pptx_bytes, slide_index)
    except IndexError as exc:
        raise HTTPException(400, str(exc))

    ref_style = None
    if reference_file is not None and reference_file.filename:
        ref_bytes = await _read_pptx(reference_file)
        ref_style = extract_reference_style(ref_bytes)

    session = store.create(
        pptx_bytes=pptx_bytes,
        slide_index=slide_index,
        scene_graph=scene_graph,
        reference_style=ref_style,
    )

    return CreateSessionResponse(
        session_id=session.id,
        scene_graph=session.scene_graph,
        reference_style=ref_style,
    )


@app.post("/sessions/{session_id}/chat", tags=["sessions"])
async def chat(session_id: str, request: ChatRequest):
    """
    Send a user message and receive an SSE stream of assistant tokens.
    The full assistant reply is appended to session history when done.
    """
    session = _get_session(session_id)

    session.messages.append(
        ChatMessage(role=ChatRole.USER, content=request.message)
    )

    system_prompt = build_chat_system_prompt(
        session.scene_graph, session.reference_style
    )

    async def _event_stream():
        full_reply = ""
        try:
            async for token in chat_stream(session.messages, system_prompt):
                full_reply += token
                yield f"data: {token}\n\n"
        except Exception as exc:
            logger.error("Chat stream error: %s", exc)
            yield f"data: [ERROR] {exc}\n\n"
        finally:
            if full_reply:
                session.messages.append(
                    ChatMessage(role=ChatRole.ASSISTANT, content=full_reply)
                )
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get(
    "/sessions/{session_id}/messages",
    response_model=List[ChatResponse],
    tags=["sessions"],
)
async def get_messages(session_id: str):
    """Return the full conversation history for a session."""
    session = _get_session(session_id)
    return [
        ChatResponse(role=m.role, content=m.content)
        for m in session.messages
    ]


@app.post(
    "/sessions/{session_id}/plan",
    response_model=GeneratePlanResponse,
    tags=["sessions"],
)
async def generate_plan(session_id: str):
    """
    Trigger the translator agent: convert the chat conversation
    into a structured ActionPlan.
    """
    session = _get_session(session_id)

    plan = await generate_plan_from_chat(
        session.scene_graph,
        session.messages,
        session.reference_style,
    )
    session.current_plan = plan
    return GeneratePlanResponse(action_plan=plan)


@app.post(
    "/sessions/{session_id}/apply",
    response_model=ApplyPlanResponse,
    tags=["sessions"],
)
async def apply_plan(session_id: str):
    """
    Execute the current action plan on the session's scene graph.
    Optionally runs the internal review agent for one correction round.
    """
    session = _get_session(session_id)
    if session.current_plan is None:
        raise HTTPException(400, "No action plan generated yet. Call /plan first.")

    old_scene = session.scene_graph
    try:
        new_scene = apply_action_plan(old_scene, session.current_plan)
    except SceneValidationError as exc:
        raise HTTPException(400, f"Validation failed after applying plan: {exc}")

    # Internal review loop (one correction round max)
    try:
        review = await review_result(session.messages, old_scene, new_scene)
        if not review.passed and review.suggested_fixes:
            from .schemas import ActionPlan
            fix_plan = ActionPlan(
                description="Auto-correction from review agent.",
                actions=review.suggested_fixes,
            )
            try:
                new_scene = apply_action_plan(new_scene, fix_plan)
            except SceneValidationError:
                logger.warning("Review fix plan failed validation, keeping original result.")
    except Exception:
        logger.info("Review agent skipped (LLM unavailable or error).")

    diff = compute_diff(old_scene, new_scene)
    session.push_scene(new_scene)
    session.current_plan = None

    return ApplyPlanResponse(updated_scene_graph=new_scene, diff=diff)


@app.post("/sessions/{session_id}/undo", tags=["sessions"])
async def undo(session_id: str):
    """Revert to the previous scene graph."""
    session = _get_session(session_id)
    if not session.undo():
        raise HTTPException(400, "Nothing to undo.")
    return {"scene_graph": session.scene_graph.model_dump()}


@app.get("/sessions/{session_id}/download", tags=["sessions"])
async def download_pptx(session_id: str):
    """Download the modified PPTX with all applied changes baked in."""
    session = _get_session(session_id)

    # Find the original scene graph (bottom of history stack or current if no edits)
    original_scene = (
        session.scene_history[0] if session.scene_history else session.scene_graph
    )

    pptx_bytes = apply_to_pptx(
        session.pptx_bytes,
        session.slide_index,
        original_scene,
        session.scene_graph,
    )

    return StreamingResponse(
        BytesIO(pptx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=edited_slide.pptx"},
    )


@app.get("/sessions/{session_id}", tags=["sessions"])
async def get_session_info(session_id: str):
    """Return current session state (scene graph, plan, history depth)."""
    session = _get_session(session_id)
    return {
        "session_id": session.id,
        "slide_index": session.slide_index,
        "scene_graph": session.scene_graph.model_dump(),
        "has_plan": session.current_plan is not None,
        "undo_depth": len(session.scene_history),
        "message_count": len(session.messages),
    }


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})
