"""
PPTX parsing: extract a normalized SceneGraph from a single slide,
and extract a ReferenceStyleSummary from an entire reference deck.
"""

from __future__ import annotations

from collections import Counter
from io import BytesIO
from typing import List, Optional

from pptx import Presentation
from pptx.enum.text import PP_ALIGN

from .schemas import (
    CandidateRole,
    ObjectType,
    ReferenceStyleSummary,
    SceneGraph,
    SceneObject,
    StyleProfile,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _guess_candidate_roles(idx: int, total: int, has_text: bool) -> List[CandidateRole]:
    if not has_text:
        return [CandidateRole.DECORATION]
    if idx == 0:
        return [CandidateRole.TITLE]
    if idx == 1:
        return [CandidateRole.SUBTITLE]
    return [CandidateRole.BODY]


_ALIGN_MAP = {
    PP_ALIGN.LEFT: "left",
    PP_ALIGN.CENTER: "center",
    PP_ALIGN.RIGHT: "right",
}


def _extract_shape_style(shape) -> tuple[
    Optional[str],   # text
    StyleProfile,
]:
    """Pull text content and style information from a single shape."""
    text: Optional[str] = None
    font_size: Optional[float] = None
    bold: Optional[bool] = None
    italic: Optional[bool] = None
    font_name: Optional[str] = None
    align: Optional[str] = None

    if shape.has_text_frame:
        text = "\n".join(
            p.text for p in shape.text_frame.paragraphs
        ).strip() or None

        for paragraph in shape.text_frame.paragraphs:
            if paragraph.alignment in _ALIGN_MAP:
                align = _ALIGN_MAP[paragraph.alignment]
            for run in paragraph.runs:
                if run.font is None:
                    continue
                if run.font.size is not None:
                    font_size = float(run.font.size.pt)
                if run.font.bold is not None:
                    bold = bool(run.font.bold)
                if run.font.italic is not None:
                    italic = bool(run.font.italic)
                if run.font.name:
                    font_name = run.font.name
                break
            if font_size is not None:
                break

    fill_color: Optional[str] = None
    try:
        if getattr(shape, "fill", None) and shape.fill.type is not None:
            rgb = getattr(shape.fill.fore_color, "rgb", None)
            if rgb is not None:
                fill_color = str(rgb)
    except Exception:
        pass

    style = StyleProfile(
        fill_color=fill_color,
        font_family=font_name,
        font_size=font_size,
        bold=bold,
        italic=italic,
        align=align,
    )
    return text, style


def _classify_shape(shape) -> ObjectType:
    if shape.has_text_frame:
        return ObjectType.TEXT_BOX
    shape_type = getattr(shape, "shape_type", None)
    if shape_type is not None:
        st = int(shape_type)
        if st == 13:
            return ObjectType.PICTURE
        if st == 6:
            return ObjectType.GROUP
        if st in (1, 5, 14):
            return ObjectType.SHAPE
    return ObjectType.OTHER


# ---------------------------------------------------------------------------
# Single-slide parsing
# ---------------------------------------------------------------------------

def parse_slide_from_pptx(bytes_data: bytes, slide_index: int) -> SceneGraph:
    """Parse one slide from a PPTX file into a normalized SceneGraph."""
    prs = Presentation(BytesIO(bytes_data))
    slides = list(prs.slides)
    if slide_index < 0 or slide_index >= len(slides):
        raise IndexError(
            f"Slide index {slide_index} is out of range "
            f"(deck has {len(slides)} slide(s))."
        )

    slide = slides[slide_index]
    shapes = list(slide.shapes)
    total = len(shapes)
    objects: List[SceneObject] = []

    for idx, shape in enumerate(shapes):
        obj_type = _classify_shape(shape)
        text, style = _extract_shape_style(shape)

        left = float(getattr(shape, "left", 0) or 0)
        top = float(getattr(shape, "top", 0) or 0)
        w = float(getattr(shape, "width", 0) or 0) or 1.0
        h = float(getattr(shape, "height", 0) or 0) or 1.0

        objects.append(SceneObject(
            id=f"obj_{idx}",
            type=obj_type,
            text=text,
            x=left,
            y=top,
            width=w,
            height=h,
            style=style,
            candidate_roles=_guess_candidate_roles(idx, total, has_text=text is not None),
        ))

    return SceneGraph(
        slide_index=slide_index,
        width=float(prs.slide_width),
        height=float(prs.slide_height),
        objects=objects,
    )


# ---------------------------------------------------------------------------
# Reference deck style extraction
# ---------------------------------------------------------------------------

def extract_reference_style(bytes_data: bytes) -> ReferenceStyleSummary:
    """
    Scan every slide in a reference deck and return an aggregated style
    summary: dominant colors, font families, typical font sizes, alignments.
    """
    prs = Presentation(BytesIO(bytes_data))

    color_counter: Counter[str] = Counter()
    font_counter: Counter[str] = Counter()
    align_counter: Counter[str] = Counter()
    title_sizes: List[float] = []
    body_sizes: List[float] = []

    for slide in prs.slides:
        shapes = list(slide.shapes)
        total = len(shapes)
        for idx, shape in enumerate(shapes):
            text, style = _extract_shape_style(shape)

            if style.fill_color:
                color_counter[style.fill_color.upper()] += 1
            if style.font_family:
                font_counter[style.font_family] += 1
            if style.align:
                align_counter[style.align] += 1

            roles = _guess_candidate_roles(idx, total, has_text=text is not None)
            if style.font_size is not None:
                if CandidateRole.TITLE in roles:
                    title_sizes.append(style.font_size)
                elif CandidateRole.BODY in roles:
                    body_sizes.append(style.font_size)

    return ReferenceStyleSummary(
        dominant_colors=[c for c, _ in color_counter.most_common(8)],
        font_families=[f for f, _ in font_counter.most_common(5)],
        title_font_sizes=sorted(set(title_sizes)),
        body_font_sizes=sorted(set(body_sizes)),
        common_alignments=[a for a, _ in align_counter.most_common(3)],
    )
