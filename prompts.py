"""
System prompt templates and constraint constants.

Two distinct personas:
  1. CHAT – a slide-design consultant that discusses improvements
     conversationally and converges toward specific instructions.
  2. PLAN – a translator agent that converts the agreed instructions
     into a structured ActionPlan JSON, resolving human names
     ("the headline") to concrete object IDs.
"""

from __future__ import annotations

import json
from typing import Optional

from .schemas import ActionType, ReferenceStyleSummary, SceneGraph


FORBIDDEN_FILL_COLORS = {
    "FF0000",  # bright red
}

SUPPORTED_ACTION_TYPES = [t.value for t in ActionType]


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _scene_graph_summary(scene: SceneGraph) -> str:
    """
    Compact textual summary of the scene graph suitable for inclusion in
    a system prompt. Lists every object with its ID, type, candidate
    roles, text snippet, position, size, and style highlights.
    """
    lines = [
        f"Slide {scene.slide_index}  "
        f"(width={scene.width}, height={scene.height})",
        "",
    ]
    for obj in scene.objects:
        text_preview = ""
        if obj.text:
            snippet = obj.text[:80].replace("\n", " ")
            text_preview = f'  text="{snippet}"'
        style_parts = []
        if obj.style.fill_color:
            style_parts.append(f"fill=#{obj.style.fill_color}")
        if obj.style.font_family:
            style_parts.append(f"font={obj.style.font_family}")
        if obj.style.font_size:
            style_parts.append(f"size={obj.style.font_size}pt")
        if obj.style.bold:
            style_parts.append("bold")
        if obj.style.align:
            style_parts.append(f"align={obj.style.align}")
        style_str = "  style=[" + ", ".join(style_parts) + "]" if style_parts else ""
        roles_str = ",".join(r.value for r in obj.candidate_roles)

        lines.append(
            f"  {obj.id}  type={obj.type.value}  roles=[{roles_str}]"
            f"  pos=({obj.x},{obj.y})  size=({obj.width}x{obj.height})"
            f"{text_preview}{style_str}"
        )
    return "\n".join(lines)


def _reference_style_block(ref: Optional[ReferenceStyleSummary]) -> str:
    if ref is None:
        return "No reference deck was provided."
    return (
        "Reference deck style summary:\n"
        f"  Dominant colors: {', '.join('#' + c for c in ref.dominant_colors) or 'none detected'}\n"
        f"  Font families: {', '.join(ref.font_families) or 'none detected'}\n"
        f"  Title font sizes: {ref.title_font_sizes or 'none detected'}\n"
        f"  Body font sizes: {ref.body_font_sizes or 'none detected'}\n"
        f"  Alignments: {', '.join(ref.common_alignments) or 'none detected'}"
    )


def build_chat_system_prompt(
    scene: SceneGraph,
    reference_style: Optional[ReferenceStyleSummary] = None,
) -> str:
    """System prompt for the design-consultant chat stage."""
    return f"""\
You are an expert slide-design consultant. The user has uploaded a \
PowerPoint slide and wants your help improving it. Below is the \
current scene graph – a structured description of every object on \
the slide – followed by an optional style reference extracted from \
a "gold standard" deck.

SCENE GRAPH
{_scene_graph_summary(scene)}

REFERENCE STYLE
{_reference_style_block(reference_style)}

YOUR ROLE
- Analyse the slide and give concrete, actionable feedback.
- Discuss improvements conversationally. Ask clarifying questions when \
the user's intent is ambiguous.
- Converge toward very specific instructions, e.g. "Shorten the headline \
to 5 words", "Left-align all body text", "Change every grey fill to #E0E0E0".
- Refer to objects by their human-readable role (e.g. "the title", \
"the second bullet") AND by their object ID (e.g. obj_0) so the user \
can verify.
- Do NOT output JSON action plans yourself. When the user is ready to \
apply changes they will trigger a separate step.
- Be concise – every message should move the conversation forward."""


def build_plan_system_prompt(
    scene: SceneGraph,
    reference_style: Optional[ReferenceStyleSummary] = None,
) -> str:
    """System prompt for the translator-agent plan-generation stage."""
    return f"""\
You are a precise translator agent. Your job is to convert the \
conversation into a structured ActionPlan that edits the slide.

SCENE GRAPH (every object with its ID)
{_scene_graph_summary(scene)}

REFERENCE STYLE
{_reference_style_block(reference_style)}

SUPPORTED ACTION TYPES
{json.dumps(SUPPORTED_ACTION_TYPES)}

RULES
1. Read the ENTIRE conversation to understand what changes were agreed.
2. For each agreed change, emit one Action targeting the correct \
object ID from the scene graph above.
3. When the user refers to "the headline" or "the title", resolve it \
to the object whose candidate_roles include "title" (or whose text \
content matches). Similarly for "subtitle", "body text", etc.
4. Quantify qualitative instructions:
   - "make it bigger" → pick a reasonable font_size increase.
   - "align left" → use move_object with dx that sets x to the \
leftmost text object's x, or use align_left.
   - "remove the grey" → set_fill_color to a nearby neutral or to \
the reference palette if available.
5. Only use action types from the SUPPORTED list. Only reference \
object IDs that exist in the scene graph.
6. fill_color must be 6-character hex RGB WITHOUT '#'.
7. Call the submit_action_plan function with your result. Do NOT \
produce any other text.

FORBIDDEN FILL COLORS (never use these)
{json.dumps(list(FORBIDDEN_FILL_COLORS))}"""


def build_review_system_prompt(
    old_scene: SceneGraph,
    new_scene: SceneGraph,
) -> str:
    """System prompt for the internal review agent (Phase 3)."""
    return f"""\
You are a quality-review agent. You will receive the conversation \
history (the agreed editing goals), the ORIGINAL scene graph, and \
the UPDATED scene graph after edits were applied.

ORIGINAL SCENE GRAPH
{_scene_graph_summary(old_scene)}

UPDATED SCENE GRAPH
{_scene_graph_summary(new_scene)}

YOUR TASK
1. Compare the two scene graphs.
2. Check whether every agreed change from the conversation was \
correctly applied.
3. Flag any issues: missed edits, wrong values, objects that moved \
unexpectedly, color violations, text truncation.
4. If issues exist, suggest specific corrective Actions (same schema \
as the action plan).
5. Call the submit_review function with your assessment."""
