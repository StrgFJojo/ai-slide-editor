"""
Scene graph diff computation.

Compares two SceneGraph instances and produces a DiffSummary listing
every per-object change (text rewrites, moves, style changes, etc.).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .schemas import DiffSummary, ObjectDiff, SceneGraph, SceneObject


def _diff_objects(old: SceneObject, new: SceneObject) -> List[ObjectDiff]:
    """Compare two SceneObjects and return a list of field-level diffs."""
    diffs: List[ObjectDiff] = []

    if old.text != new.text:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="text",
            old_value=old.text,
            new_value=new.text,
        ))
    if old.x != new.x or old.y != new.y:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="position",
            old_value=f"({old.x}, {old.y})",
            new_value=f"({new.x}, {new.y})",
        ))
    if old.width != new.width or old.height != new.height:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="size",
            old_value=f"{old.width}x{old.height}",
            new_value=f"{new.width}x{new.height}",
        ))
    if old.style.fill_color != new.style.fill_color:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="fill_color",
            old_value=old.style.fill_color,
            new_value=new.style.fill_color,
        ))
    if old.style.font_size != new.style.font_size:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="font_size",
            old_value=str(old.style.font_size) if old.style.font_size else None,
            new_value=str(new.style.font_size) if new.style.font_size else None,
        ))
    if old.style.font_family != new.style.font_family:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="font_family",
            old_value=old.style.font_family,
            new_value=new.style.font_family,
        ))
    if old.style.bold != new.style.bold:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="bold",
            old_value=str(old.style.bold),
            new_value=str(new.style.bold),
        ))
    if old.style.align != new.style.align:
        diffs.append(ObjectDiff(
            object_id=old.id,
            field="align",
            old_value=old.style.align,
            new_value=new.style.align,
        ))
    return diffs


def compute_diff(old: SceneGraph, new: SceneGraph) -> DiffSummary:
    """Compare two scene graphs and return a structured diff summary."""
    old_by_id: Dict[str, SceneObject] = {o.id: o for o in old.objects}
    new_by_id: Dict[str, SceneObject] = {o.id: o for o in new.objects}

    changes: List[ObjectDiff] = []

    # Diffs for objects present in both
    for obj_id, old_obj in old_by_id.items():
        new_obj = new_by_id.get(obj_id)
        if new_obj is None:
            changes.append(ObjectDiff(
                object_id=obj_id,
                field="deleted",
                old_value=old_obj.type.value,
                new_value=None,
            ))
            continue
        changes.extend(_diff_objects(old_obj, new_obj))

    # Objects that only exist in new (shouldn't happen often in v1)
    for obj_id in new_by_id:
        if obj_id not in old_by_id:
            changes.append(ObjectDiff(
                object_id=obj_id,
                field="added",
                old_value=None,
                new_value=new_by_id[obj_id].type.value,
            ))

    summary_parts: List[str] = []
    if changes:
        summary_parts.append(f"{len(changes)} change(s) across the slide.")
        text_changes = [c for c in changes if c.field == "text"]
        if text_changes:
            summary_parts.append(f"{len(text_changes)} text rewrite(s).")
        move_changes = [c for c in changes if c.field == "position"]
        if move_changes:
            summary_parts.append(f"{len(move_changes)} object(s) moved.")
        color_changes = [c for c in changes if c.field == "fill_color"]
        if color_changes:
            summary_parts.append(f"{len(color_changes)} fill color change(s).")
    else:
        summary_parts.append("No changes detected.")

    return DiffSummary(
        changes=changes,
        summary_text=" ".join(summary_parts),
    )
