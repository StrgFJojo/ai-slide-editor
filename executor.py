"""
Deterministic executor: applies an ActionPlan to a SceneGraph.

The executor never calls the LLM. It operates purely on the structured
ActionPlan and produces a new SceneGraph. Validation is run after
application; violations raise ValidationError.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Dict

from .schemas import SceneGraph, ActionPlan, ActionType
from .validator import validate_scene, ValidationError


def apply_action_plan(scene: SceneGraph, plan: ActionPlan) -> SceneGraph:
    """
    Apply an ActionPlan to a SceneGraph deterministically.
    Returns a new SceneGraph; the original is not mutated.
    """
    updated = deepcopy(scene)
    obj_index: Dict[str, int] = {
        obj.id: idx for idx, obj in enumerate(updated.objects)
    }

    # Collect IDs marked for deletion so we can remove them at the end
    delete_ids: set[str] = set()

    for action in plan.actions:
        idx = obj_index.get(action.target_object_id)
        if idx is None:
            continue
        obj = updated.objects[idx]

        if action.type == ActionType.REWRITE_TEXT and action.text is not None:
            obj.text = action.text

        elif action.type == ActionType.SET_FILL_COLOR and action.fill_color is not None:
            obj.style.fill_color = action.fill_color.upper()

        elif action.type == ActionType.ALIGN_LEFT:
            obj.style.align = "left"

        elif action.type == ActionType.MOVE_OBJECT:
            obj.x += action.dx or 0.0
            obj.y += action.dy or 0.0

        elif action.type == ActionType.SET_FONT_SIZE and action.font_size is not None:
            obj.style.font_size = action.font_size

        elif action.type == ActionType.SET_FONT_FAMILY and action.font_family is not None:
            obj.style.font_family = action.font_family

        elif action.type == ActionType.RESIZE_OBJECT:
            if action.new_width is not None:
                obj.width = action.new_width
            if action.new_height is not None:
                obj.height = action.new_height

        elif action.type == ActionType.DELETE_OBJECT:
            delete_ids.add(action.target_object_id)

    if delete_ids:
        updated.objects = [
            obj for obj in updated.objects if obj.id not in delete_ids
        ]

    validate_scene(updated)
    return updated
