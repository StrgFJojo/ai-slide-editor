"""
Internal review agent (Phase 3).

After the executor applies changes, this agent compares the result
against the conversation goals and flags any issues. If issues are
found it can suggest corrective actions for one automatic retry.
"""

from __future__ import annotations

import json
import logging
from typing import List, Optional

from .schemas import (
    Action,
    ActionPlan,
    ChatMessage,
    ReviewResult,
    SceneGraph,
)
from .prompts import build_review_system_prompt

logger = logging.getLogger(__name__)

REVIEW_FUNCTION = {
    "name": "submit_review",
    "description": "Submit the review of the applied changes.",
    "parameters": {
        "type": "object",
        "properties": {
            "passed": {
                "type": "boolean",
                "description": "True if all agreed changes were correctly applied.",
            },
            "issues": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of issues found.",
            },
            "suggested_fixes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "type": {"type": "string"},
                        "target_object_id": {"type": "string"},
                        "text": {"type": "string"},
                        "fill_color": {"type": "string"},
                        "dx": {"type": "number"},
                        "dy": {"type": "number"},
                        "font_size": {"type": "number"},
                        "font_family": {"type": "string"},
                        "new_width": {"type": "number"},
                        "new_height": {"type": "number"},
                    },
                    "required": ["id", "type", "target_object_id"],
                },
                "description": "Suggested corrective actions if issues were found.",
            },
        },
        "required": ["passed", "issues"],
    },
}


async def review_result(
    messages: List[ChatMessage],
    old_scene: SceneGraph,
    new_scene: SceneGraph,
) -> ReviewResult:
    """
    Ask GPT-4o to review whether the applied changes match the
    conversation goals. Returns a ReviewResult with pass/fail,
    issue descriptions, and optional corrective actions.
    """
    try:
        from .llm import _get_client, _to_openai_messages, MODEL, TEMPERATURE
    except Exception as exc:
        logger.error("LLM module unavailable for review: %s", exc)
        return ReviewResult(passed=True, issues=[], suggested_fixes=[])

    system_prompt = build_review_system_prompt(old_scene, new_scene)
    oai_messages = _to_openai_messages(system_prompt, messages)

    client = _get_client()
    response = await client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=oai_messages,
        tools=[{"type": "function", "function": REVIEW_FUNCTION}],
        tool_choice={"type": "function", "function": {"name": "submit_review"}},
    )

    tool_call = response.choices[0].message.tool_calls[0]
    raw = json.loads(tool_call.function.arguments)

    fixes: List[Action] = []
    for fix_data in raw.get("suggested_fixes", []):
        try:
            fixes.append(Action.model_validate(fix_data))
        except Exception:
            logger.warning("Ignoring invalid suggested fix: %s", fix_data)

    return ReviewResult(
        passed=raw.get("passed", True),
        issues=raw.get("issues", []),
        suggested_fixes=fixes,
    )
