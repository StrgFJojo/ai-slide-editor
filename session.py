"""
In-memory session store for the slide editor.

Each session tracks: uploaded PPTX bytes, parsed scene graph, optional
reference style, chat history, current action plan, and scene graph
history for undo support.  Sessions auto-expire after SESSION_TTL_SECONDS.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .schemas import (
    ActionPlan,
    ChatMessage,
    ReferenceStyleSummary,
    SceneGraph,
)

SESSION_TTL_SECONDS = 3600  # 1 hour


@dataclass
class Session:
    id: str
    pptx_bytes: bytes
    slide_index: int
    scene_graph: SceneGraph
    reference_style: Optional[ReferenceStyleSummary] = None
    messages: List[ChatMessage] = field(default_factory=list)
    current_plan: Optional[ActionPlan] = None
    # Stack of previous scene graphs for undo support
    scene_history: List[SceneGraph] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_active = time.time()

    @property
    def is_expired(self) -> bool:
        return (time.time() - self.last_active) > SESSION_TTL_SECONDS

    def push_scene(self, new_scene: SceneGraph) -> None:
        """Save current scene graph to history, then replace it."""
        self.scene_history.append(self.scene_graph)
        self.scene_graph = new_scene

    def undo(self) -> bool:
        """Pop the last scene graph from history. Returns False if nothing to undo."""
        if not self.scene_history:
            return False
        self.scene_graph = self.scene_history.pop()
        self.current_plan = None
        return True


class SessionStore:
    """Thread-safe (asyncio-safe) in-memory session store with TTL cleanup."""

    def __init__(self) -> None:
        self._sessions: Dict[str, Session] = {}
        self._cleanup_task: Optional[asyncio.Task] = None

    def create(
        self,
        pptx_bytes: bytes,
        slide_index: int,
        scene_graph: SceneGraph,
        reference_style: Optional[ReferenceStyleSummary] = None,
    ) -> Session:
        session_id = uuid.uuid4().hex
        session = Session(
            id=session_id,
            pptx_bytes=pptx_bytes,
            slide_index=slide_index,
            scene_graph=scene_graph,
            reference_style=reference_style,
        )
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Optional[Session]:
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if session.is_expired:
            del self._sessions[session_id]
            return None
        session.touch()
        return session

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def _purge_expired(self) -> int:
        expired = [sid for sid, s in self._sessions.items() if s.is_expired]
        for sid in expired:
            del self._sessions[sid]
        return len(expired)

    async def start_cleanup_loop(self, interval: int = 300) -> None:
        """Periodically purge expired sessions (runs as a background task)."""
        async def _loop() -> None:
            while True:
                await asyncio.sleep(interval)
                count = self._purge_expired()
                if count:
                    import logging
                    logging.getLogger(__name__).info(
                        "Purged %d expired session(s).", count
                    )
        self._cleanup_task = asyncio.create_task(_loop())

    async def stop_cleanup_loop(self) -> None:
        if self._cleanup_task:
            self._cleanup_task.cancel()
            self._cleanup_task = None


# Singleton used by the FastAPI app via dependency injection
store = SessionStore()
