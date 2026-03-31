"""
Planner: convert a chat conversation into a validated ActionPlan.

The planner extracts the most recent precise instruction block
(delimited by markers) from the chat history and sends ONLY those
instructions to the translator agent. The translator does mechanical
object-ID mapping — no interpretation or quantification.

Fallback: deterministic string-matching for simple instructions (useful
when no API key is configured or during testing).
"""

from __future__ import annotations

import logging
from typing import List, Optional, Set

from .schemas import (
    ActionPlan,
    ActionType,
    ChatMessage,
    ChatRole,
    PlanEditsRequest,
    PlanEditsResponse,
    ReferenceStyleSummary,
    SceneGraph,
)
from .prompts import (
    build_plan_system_prompt,
    FORBIDDEN_FILL_COLORS,
    INSTRUCTION_BLOCK_START,
    INSTRUCTION_BLOCK_END,
)
from .validator import validate_scene

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Instruction extraction
# ---------------------------------------------------------------------------

def extract_precise_instructions(messages: List[ChatMessage]) -> Optional[str]:
    """
    Walk the chat history backwards and find the most recent message
    containing a precise instruction block (delimited by markers).
    Returns the instruction text, or None if no block was found.
    """
    for msg in reversed(messages):
        content = msg.content
        start_idx = content.rfind(INSTRUCTION_BLOCK_START)
        end_idx = content.rfind(INSTRUCTION_BLOCK_END)
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            block = content[start_idx + len(INSTRUCTION_BLOCK_START):end_idx].strip()
            if block:
                return block
    return None


# ---------------------------------------------------------------------------
# Plan validation against the scene graph
# ---------------------------------------------------------------------------

def validate_plan(plan: ActionPlan, scene: SceneGraph) -> ActionPlan:
    """
    Post-validate a generated plan: drop actions that reference
    non-existent object IDs, and warn about them.
    """
    valid_ids: Set[str] = {obj.id for obj in scene.objects}
    clean_actions = []
    for action in plan.actions:
        if action.target_object_id not in valid_ids:
            logger.warning(
                "Dropping action %s: target %s not in scene graph.",
                action.id,
                action.target_object_id,
            )
            continue
        clean_actions.append(action)
    return ActionPlan(description=plan.description, actions=clean_actions)


# ---------------------------------------------------------------------------
# LLM-based plan generation (primary path)
# ---------------------------------------------------------------------------

async def generate_plan_from_chat(
    scene: SceneGraph,
    messages: List[ChatMessage],
    reference_style: Optional[ReferenceStyleSummary] = None,
) -> ActionPlan:
    """
    Extract precise instructions from the conversation, then send
    them to the translator agent for mechanical object-ID mapping.
    """
    try:
        from .llm import generate_action_plan
    except Exception as exc:
        logger.error("LLM module unavailable: %s", exc)
        return ActionPlan(
            description="LLM unavailable — no actions generated.",
            actions=[],
        )

    instructions = extract_precise_instructions(messages)
    if not instructions:
        return ActionPlan(
            description="No precise instruction block found in the conversation. "
                        "Ask the assistant to produce specific instructions first.",
            actions=[],
        )

    # Build a focused message list for the translator: just the instructions
    translator_messages = [
        ChatMessage(
            role=ChatRole.USER,
            content=(
                "Here are the exact editing instructions to apply. "
                "Map each one to the correct object and produce the action plan.\n\n"
                f"{instructions}"
            ),
        )
    ]

    system_prompt = build_plan_system_prompt(scene, reference_style)
    plan = await generate_action_plan(translator_messages, system_prompt)
    return validate_plan(plan, scene)


# ---------------------------------------------------------------------------
# Deterministic fallback (for testing / no-API-key scenarios)
# ---------------------------------------------------------------------------

def _deterministic_plan(scene: SceneGraph, instruction: str) -> ActionPlan:
    """Simple string-matching planner preserved from the original MVP."""
    from .schemas import Action

    normalized = instruction.strip().lower()
    if not normalized:
        return ActionPlan(description="No-op: empty instruction.", actions=[])

    actions: list[Action] = []

    if "align left" in normalized or "left align" in normalized:
        if scene.objects:
            leftmost_x = min(obj.x for obj in scene.objects)
            for idx, obj in enumerate(scene.objects):
                if obj.text is None:
                    continue
                dx = leftmost_x - obj.x
                if dx == 0:
                    continue
                actions.append(Action(
                    id=f"align_{idx}",
                    type=ActionType.MOVE_OBJECT,
                    target_object_id=obj.id,
                    dx=dx,
                    dy=0.0,
                ))
        return ActionPlan(
            description="Left-align all text objects.",
            actions=actions,
        )

    if normalized.startswith("rewrite to:"):
        replacement = instruction[len("rewrite to:"):].strip()
        if not replacement:
            return ActionPlan(description="No-op: missing replacement text.", actions=[])
        for idx, obj in enumerate(scene.objects):
            if obj.text is None:
                continue
            actions.append(Action(
                id=f"rewrite_{idx}",
                type=ActionType.REWRITE_TEXT,
                target_object_id=obj.id,
                text=replacement,
            ))
        return ActionPlan(
            description="Rewrite all text objects.",
            actions=actions,
        )

    if normalized.startswith("set fill color:"):
        color = instruction[len("set fill color:"):].strip().lstrip("#").upper()
        if color in FORBIDDEN_FILL_COLORS:
            return ActionPlan(description="No-op: forbidden color.", actions=[])
        for idx, obj in enumerate(scene.objects):
            actions.append(Action(
                id=f"fill_{idx}",
                type=ActionType.SET_FILL_COLOR,
                target_object_id=obj.id,
                fill_color=color,
            ))
        return ActionPlan(
            description=f"Set fill color to #{color}.",
            actions=actions,
        )

    if normalized.startswith("set font size:"):
        try:
            size = float(instruction[len("set font size:"):].strip())
        except ValueError:
            return ActionPlan(description="No-op: invalid font size.", actions=[])
        for idx, obj in enumerate(scene.objects):
            if obj.text is None:
                continue
            actions.append(Action(
                id=f"font_{idx}",
                type=ActionType.SET_FONT_SIZE,
                target_object_id=obj.id,
                font_size=size,
            ))
        return ActionPlan(
            description=f"Set font size to {size}pt.",
            actions=actions,
        )

    return ActionPlan(
        description="No-op: instruction did not match any pattern.",
        actions=[],
    )


def plan_edits_deterministic(request: PlanEditsRequest) -> PlanEditsResponse:
    """Legacy deterministic planner (kept for backward-compat endpoints)."""
    validate_scene(request.scene_graph)
    plan = _deterministic_plan(request.scene_graph, request.instruction)
    return PlanEditsResponse(action_plan=plan)
