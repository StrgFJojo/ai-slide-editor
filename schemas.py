from __future__ import annotations

from enum import Enum
from typing import List, Optional, Literal

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ObjectType(str, Enum):
    SHAPE = "shape"
    TEXT_BOX = "text_box"
    PICTURE = "picture"
    TABLE = "table"
    GROUP = "group"
    OTHER = "other"


class CandidateRole(str, Enum):
    TITLE = "title"
    SUBTITLE = "subtitle"
    BODY = "body"
    CALLOUT = "callout"
    DECORATION = "decoration"
    IMAGE = "image"
    UNKNOWN = "unknown"


class ActionType(str, Enum):
    REWRITE_TEXT = "rewrite_text"
    SET_FILL_COLOR = "set_fill_color"
    ALIGN_LEFT = "align_left"
    MOVE_OBJECT = "move_object"
    SET_FONT_SIZE = "set_font_size"
    SET_FONT_FAMILY = "set_font_family"
    RESIZE_OBJECT = "resize_object"
    DELETE_OBJECT = "delete_object"


class ChatRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


# ---------------------------------------------------------------------------
# Style & Scene Graph
# ---------------------------------------------------------------------------

class StyleProfile(BaseModel):
    fill_color: Optional[str] = Field(
        default=None,
        description="Hex RGB color without '#', e.g. 'FF0000'. None means no fill.",
        pattern=r"^[0-9A-Fa-f]{6}$",
    )
    font_family: Optional[str] = Field(
        default=None,
        description="Name of the font family if applicable.",
    )
    font_size: Optional[float] = Field(
        default=None,
        ge=1,
        le=400,
        description="Font size in points for text objects.",
    )
    bold: Optional[bool] = None
    italic: Optional[bool] = None
    align: Optional[Literal["left", "center", "right"]] = None


class ReferenceStyleSummary(BaseModel):
    """Aggregated style signals extracted from a reference deck."""
    dominant_colors: List[str] = Field(
        default_factory=list,
        description="Most common fill colors (hex RGB) across the deck.",
    )
    font_families: List[str] = Field(
        default_factory=list,
        description="Font families found in the deck, ordered by frequency.",
    )
    title_font_sizes: List[float] = Field(
        default_factory=list,
        description="Font sizes used in title-role objects.",
    )
    body_font_sizes: List[float] = Field(
        default_factory=list,
        description="Font sizes used in body-role objects.",
    )
    common_alignments: List[str] = Field(
        default_factory=list,
        description="Text alignments found, ordered by frequency.",
    )


class SceneObject(BaseModel):
    id: str = Field(..., description="Stable identifier for the object within the slide.")
    type: ObjectType
    text: Optional[str] = Field(
        default=None,
        description="Visible text content if present.",
    )
    x: float = Field(..., description="Left position in EMU.")
    y: float = Field(..., description="Top position in EMU.")
    width: float = Field(..., gt=0, description="Width in EMU.")
    height: float = Field(..., gt=0, description="Height in EMU.")
    style: StyleProfile = Field(default_factory=StyleProfile)
    candidate_roles: List[CandidateRole] = Field(
        default_factory=list,
        description="Heuristic guesses for the semantic role of the object.",
    )

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


class SceneGraph(BaseModel):
    slide_index: int = Field(..., ge=0, description="Zero-based index of the slide.")
    width: float = Field(..., gt=0, description="Slide width in EMU.")
    height: float = Field(..., gt=0, description="Slide height in EMU.")
    objects: List[SceneObject] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Action Plan
# ---------------------------------------------------------------------------

class Action(BaseModel):
    id: str = Field(..., description="Stable ID within the action plan.")
    type: ActionType
    target_object_id: str = Field(..., description="ID of the target SceneObject.")
    text: Optional[str] = None
    fill_color: Optional[str] = Field(default=None, pattern=r"^[0-9A-Fa-f]{6}$")
    dx: Optional[float] = None
    dy: Optional[float] = None
    font_size: Optional[float] = Field(default=None, ge=1, le=400)
    font_family: Optional[str] = None
    new_width: Optional[float] = Field(default=None, gt=0)
    new_height: Optional[float] = Field(default=None, gt=0)

    @field_validator("text")
    @classmethod
    def _validate_text_for_rewrite(cls, v: Optional[str], info) -> Optional[str]:
        if info.data.get("type") == ActionType.REWRITE_TEXT and not v:
            raise ValueError("rewrite_text action requires non-empty 'text'.")
        return v


class ActionPlan(BaseModel):
    description: str = Field(
        ...,
        description="Human-readable description of the plan.",
    )
    actions: List[Action] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    role: ChatRole
    content: str


# ---------------------------------------------------------------------------
# Diff
# ---------------------------------------------------------------------------

class ObjectDiff(BaseModel):
    object_id: str
    field: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None


class DiffSummary(BaseModel):
    changes: List[ObjectDiff] = Field(default_factory=list)
    summary_text: str = ""


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------

class ReviewResult(BaseModel):
    passed: bool
    issues: List[str] = Field(default_factory=list)
    suggested_fixes: List[Action] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request / response envelopes
# ---------------------------------------------------------------------------

class ParseSlideResponse(BaseModel):
    scene_graph: SceneGraph


class PlanEditsRequest(BaseModel):
    scene_graph: SceneGraph
    instruction: str = Field(..., description="High-level editing instruction.")


class PlanEditsResponse(BaseModel):
    action_plan: ActionPlan


class ApplyEditsRequest(BaseModel):
    scene_graph: SceneGraph
    action_plan: ActionPlan


class ApplyEditsResponse(BaseModel):
    updated_scene_graph: SceneGraph
    diff: Optional[DiffSummary] = None


class CreateSessionResponse(BaseModel):
    session_id: str
    scene_graph: SceneGraph
    reference_style: Optional[ReferenceStyleSummary] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


class ChatResponse(BaseModel):
    role: ChatRole = ChatRole.ASSISTANT
    content: str


class GeneratePlanResponse(BaseModel):
    action_plan: ActionPlan


class ApplyPlanResponse(BaseModel):
    updated_scene_graph: SceneGraph
    diff: DiffSummary
