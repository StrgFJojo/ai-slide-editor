"""
Thin async wrapper around the OpenAI API.

Public surface:
    chat_stream  – yields token deltas for conversational chat (SSE).
    generate_action_plan – returns a validated ActionPlan via structured output.
"""

from __future__ import annotations

import json
import logging
import os
from typing import AsyncGenerator, List, Optional

from openai import AsyncOpenAI

from .schemas import ActionPlan, ChatMessage

logger = logging.getLogger(__name__)

_client: Optional[AsyncOpenAI] = None

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
TEMPERATURE = 0  # deterministic


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. "
                "Export it or add it to a .env file."
            )
        _client = AsyncOpenAI(api_key=api_key)
    return _client


def _to_openai_messages(
    system_prompt: str,
    messages: List[ChatMessage],
) -> list[dict]:
    """Convert our ChatMessage list into the OpenAI messages format."""
    out: list[dict] = [{"role": "system", "content": system_prompt}]
    for m in messages:
        out.append({"role": m.role.value, "content": m.content})
    return out


# ---------------------------------------------------------------------------
# Streaming chat (for the design-consultant conversation)
# ---------------------------------------------------------------------------

async def chat_stream(
    messages: List[ChatMessage],
    system_prompt: str,
) -> AsyncGenerator[str, None]:
    """
    Stream assistant token deltas back to the caller.
    Each yielded string is a small text chunk suitable for SSE.
    """
    client = _get_client()
    oai_messages = _to_openai_messages(system_prompt, messages)

    stream = await client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=oai_messages,
        stream=True,
    )

    async for chunk in stream:
        delta = chunk.choices[0].delta
        if delta.content:
            yield delta.content


# ---------------------------------------------------------------------------
# Structured action-plan generation (the "translator agent")
# ---------------------------------------------------------------------------

ACTION_PLAN_FUNCTION = {
    "name": "submit_action_plan",
    "description": "Submit a structured action plan to edit the slide.",
    "parameters": {
        "type": "object",
        "properties": {
            "description": {
                "type": "string",
                "description": "Human-readable summary of the planned changes.",
            },
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "type": {
                            "type": "string",
                            "enum": [
                                "rewrite_text",
                                "set_fill_color",
                                "align_left",
                                "move_object",
                                "set_font_size",
                                "set_font_family",
                                "resize_object",
                                "delete_object",
                            ],
                        },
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
            },
        },
        "required": ["description", "actions"],
    },
}


async def generate_action_plan(
    messages: List[ChatMessage],
    system_prompt: str,
    retry_on_validation: bool = True,
) -> ActionPlan:
    """
    Ask GPT-4o to produce a structured ActionPlan via function calling.
    Validates the result with Pydantic; retries once if validation fails.
    """
    client = _get_client()
    oai_messages = _to_openai_messages(system_prompt, messages)

    response = await client.chat.completions.create(
        model=MODEL,
        temperature=TEMPERATURE,
        messages=oai_messages,
        tools=[{"type": "function", "function": ACTION_PLAN_FUNCTION}],
        tool_choice={"type": "function", "function": {"name": "submit_action_plan"}},
    )

    tool_call = response.choices[0].message.tool_calls[0]
    raw_args = json.loads(tool_call.function.arguments)

    try:
        plan = ActionPlan.model_validate(raw_args)
    except Exception as exc:
        if not retry_on_validation:
            raise
        logger.warning("ActionPlan validation failed (%s), retrying once.", exc)
        # Append the error so GPT can self-correct
        oai_messages.append(response.choices[0].message.model_dump())
        oai_messages.append({
            "role": "tool",
            "tool_call_id": tool_call.id,
            "content": f"Validation error: {exc}. Fix the JSON and resubmit.",
        })
        response = await client.chat.completions.create(
            model=MODEL,
            temperature=TEMPERATURE,
            messages=oai_messages,
            tools=[{"type": "function", "function": ACTION_PLAN_FUNCTION}],
            tool_choice={"type": "function", "function": {"name": "submit_action_plan"}},
        )
        tool_call = response.choices[0].message.tool_calls[0]
        raw_args = json.loads(tool_call.function.arguments)
        plan = ActionPlan.model_validate(raw_args)

    return plan
