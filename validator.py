"""
Deterministic validation checks for scene graphs.

All checks are pure functions of the SceneGraph – no LLM calls.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .schemas import ReferenceStyleSummary, SceneGraph, SceneObject


FORBIDDEN_FILL_COLORS = {
    "FF0000",
}

# 0.25 inches in EMU (1 inch = 914400 EMU)
MIN_MARGIN_EMU = 228600


class ValidationError(Exception):
    """Raised when a deterministic constraint is violated."""


def _rects_overlap(a: SceneObject, b: SceneObject) -> bool:
    return not (
        a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y
    )


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def validate_within_bounds(scene: SceneGraph) -> None:
    for obj in scene.objects:
        if obj.x < 0 or obj.y < 0:
            raise ValidationError(
                f"Object {obj.id} has negative position: ({obj.x}, {obj.y})."
            )
        if obj.right > scene.width or obj.bottom > scene.height:
            raise ValidationError(
                f"Object {obj.id} exceeds slide bounds: "
                f"right={obj.right} vs width={scene.width}, "
                f"bottom={obj.bottom} vs height={scene.height}."
            )


def validate_no_forbidden_colors(scene: SceneGraph) -> None:
    for obj in scene.objects:
        color = obj.style.fill_color
        if color and color.upper() in FORBIDDEN_FILL_COLORS:
            raise ValidationError(
                f"Object {obj.id} uses forbidden fill color #{color}."
            )


def validate_no_excessive_overlap(
    scene: SceneGraph, max_overlaps: int = 10
) -> None:
    objs = scene.objects
    count = 0
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            if _rects_overlap(objs[i], objs[j]):
                count += 1
                if count > max_overlaps:
                    raise ValidationError(
                        "Too many overlapping objects detected."
                    )


def validate_minimum_spacing(scene: SceneGraph) -> None:
    """Warn-level check: objects should have minimal margin between them."""
    objs = scene.objects
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            a, b = objs[i], objs[j]
            h_gap = max(b.x - a.right, a.x - b.right)
            v_gap = max(b.y - a.bottom, a.y - b.bottom)
            if h_gap < 0 and v_gap < 0:
                continue
            gap = min(
                h_gap if h_gap >= 0 else float("inf"),
                v_gap if v_gap >= 0 else float("inf"),
            )
            if 0 < gap < MIN_MARGIN_EMU:
                raise ValidationError(
                    f"Objects {a.id} and {b.id} are too close "
                    f"(gap={gap:.0f} EMU, min={MIN_MARGIN_EMU})."
                )


def validate_font_consistency(scene: SceneGraph) -> None:
    """Check that no more than 2 distinct font families are used."""
    families = set()
    for obj in scene.objects:
        if obj.style.font_family:
            families.add(obj.style.font_family)
    if len(families) > 2:
        raise ValidationError(
            f"Too many font families ({len(families)}): {families}. "
            "A clean slide should use at most 2."
        )


def validate_color_consistency(
    scene: SceneGraph,
    reference: Optional[ReferenceStyleSummary] = None,
) -> List[str]:
    """
    Soft check: return warnings (not exceptions) when colors deviate
    from the reference palette. Returns a list of warning strings.
    """
    if reference is None or not reference.dominant_colors:
        return []
    palette = {c.upper() for c in reference.dominant_colors}
    warnings: List[str] = []
    for obj in scene.objects:
        if obj.style.fill_color and obj.style.fill_color.upper() not in palette:
            warnings.append(
                f"Object {obj.id} fill #{obj.style.fill_color} "
                f"is not in the reference palette."
            )
    return warnings


# ---------------------------------------------------------------------------
# Main validation entry point
# ---------------------------------------------------------------------------

def validate_scene(scene: SceneGraph) -> None:
    """Run all hard validation checks. Raises ValidationError on failure."""
    validate_within_bounds(scene)
    validate_no_forbidden_colors(scene)
    validate_no_excessive_overlap(scene)
