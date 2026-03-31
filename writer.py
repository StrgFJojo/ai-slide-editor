"""
PPTX writer: apply SceneGraph diffs back to the original PPTX file.

Strategy: re-open the original PPTX bytes, iterate shapes in the same
order the parser used (enumerate(slide.shapes)), compare old vs new
SceneObject at each index, and apply changes via python-pptx.
"""

from __future__ import annotations

import logging
from io import BytesIO

from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor

from .schemas import SceneGraph, SceneObject

logger = logging.getLogger(__name__)


def _apply_text_change(shape, old_obj: SceneObject, new_obj: SceneObject) -> None:
    """Update text content while preserving formatting of the first run."""
    if old_obj.text == new_obj.text:
        return
    if new_obj.text is None or not shape.has_text_frame:
        return

    tf = shape.text_frame
    if tf.paragraphs and tf.paragraphs[0].runs:
        # Preserve the first run's formatting by only replacing its text,
        # then clear any subsequent runs/paragraphs.
        first_run = tf.paragraphs[0].runs[0]
        first_run.text = new_obj.text
        # Remove extra runs in the first paragraph
        for run in tf.paragraphs[0].runs[1:]:
            run.text = ""
        # Clear subsequent paragraphs
        for para in tf.paragraphs[1:]:
            for run in para.runs:
                run.text = ""
    else:
        tf.text = new_obj.text


def _apply_fill_change(shape, old_obj: SceneObject, new_obj: SceneObject) -> None:
    if old_obj.style.fill_color == new_obj.style.fill_color:
        return
    if new_obj.style.fill_color is None:
        return
    try:
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(new_obj.style.fill_color)
    except Exception:
        logger.warning("Could not set fill color on %s", new_obj.id)


def _apply_position_change(shape, old_obj: SceneObject, new_obj: SceneObject) -> None:
    if old_obj.x != new_obj.x:
        shape.left = Emu(int(new_obj.x))
    if old_obj.y != new_obj.y:
        shape.top = Emu(int(new_obj.y))


def _apply_size_change(shape, old_obj: SceneObject, new_obj: SceneObject) -> None:
    if old_obj.width != new_obj.width:
        shape.width = Emu(int(new_obj.width))
    if old_obj.height != new_obj.height:
        shape.height = Emu(int(new_obj.height))


def _apply_font_changes(shape, old_obj: SceneObject, new_obj: SceneObject) -> None:
    if not shape.has_text_frame:
        return

    size_changed = old_obj.style.font_size != new_obj.style.font_size
    family_changed = old_obj.style.font_family != new_obj.style.font_family

    if not size_changed and not family_changed:
        return

    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            if size_changed and new_obj.style.font_size is not None:
                run.font.size = Pt(new_obj.style.font_size)
            if family_changed and new_obj.style.font_family is not None:
                run.font.name = new_obj.style.font_family


def apply_to_pptx(
    original_bytes: bytes,
    slide_index: int,
    old_scene: SceneGraph,
    new_scene: SceneGraph,
) -> bytes:
    """
    Apply the diff between old_scene and new_scene to the original PPTX.
    Returns the modified PPTX as bytes.
    """
    prs = Presentation(BytesIO(original_bytes))
    slide = list(prs.slides)[slide_index]
    shapes = list(slide.shapes)

    # Build a lookup from object ID to new SceneObject
    new_by_id = {obj.id: obj for obj in new_scene.objects}
    deleted_ids = {obj.id for obj in old_scene.objects} - {obj.id for obj in new_scene.objects}

    for idx, shape in enumerate(shapes):
        obj_id = f"obj_{idx}"
        if obj_id in deleted_ids:
            # python-pptx doesn't have a clean delete API; remove the XML element
            sp = shape._element
            sp.getparent().remove(sp)
            continue

        old_obj = next((o for o in old_scene.objects if o.id == obj_id), None)
        new_obj = new_by_id.get(obj_id)
        if old_obj is None or new_obj is None:
            continue

        _apply_text_change(shape, old_obj, new_obj)
        _apply_fill_change(shape, old_obj, new_obj)
        _apply_position_change(shape, old_obj, new_obj)
        _apply_size_change(shape, old_obj, new_obj)
        _apply_font_changes(shape, old_obj, new_obj)

    out = BytesIO()
    prs.save(out)
    return out.getvalue()
