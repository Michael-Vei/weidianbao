"""Core AI Agent logic."""

import os
from typing import Any

from openai import OpenAI

from app.tools import tool_registry

MODEL_TIMEOUT_SECONDS = 30.0
MAX_TOOL_ROUNDS = 4
MAX_CALLS_PER_ROUND = 8
DEFAULT_ENABLED_TOOLS = "get_current_time,calculator,unit_converter"


class InvalidModelResponseError(Exception):
    """The provider returned no usable completed text response."""


def _reasoning_item(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    return item.model_dump(exclude_none=True)


def _tool_descriptions() -> list[dict[str, Any]]:
    configured = os.getenv("WEIDIANBAO_ENABLED_TOOLS", DEFAULT_ENABLED_TOOLS)
    names = {name.strip() for name in configured.split(",") if name.strip()}
    return [schema for schema in tool_registry.schemas() if schema["name"] in names]


def reply_to(message: str, history: list[dict[str, str]] | None = None) -> str:
    """Send the current message and optional conversation history to the model."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise RuntimeError("AI_API_KEY is not configured")

    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("AI_MODEL", "deepseek-flash")
    messages: list[dict[str, Any]] = [*(history or []), {"role": "user", "content": message}]
    model_input: str | list[dict[str, Any]] = messages if history else message
    seen_calls: set[str] = set()
    descriptions = _tool_descriptions()
    tool_options = {"tools": descriptions} if descriptions else {}
    with OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=MODEL_TIMEOUT_SECONDS,
        max_retries=0,
    ) as client:
        for round_number in range(MAX_TOOL_ROUNDS + 1):
            response = client.responses.create(
                model=model,
                instructions=(
                    "You are Weidianbao, a helpful AI assistant. "
                    "Answer clearly and honestly. If you are unsure, say so."
                ),
                input=model_input,
                **tool_options,
            )
            if getattr(response, "status", None) not in (None, "completed"):
                raise InvalidModelResponseError("The model response was incomplete.")

            output = getattr(response, "output", None) or []
            calls = [item for item in output if getattr(item, "type", None) == "function_call"]
            if not calls:
                answer = getattr(response, "output_text", None)
                if not isinstance(answer, str) or not answer.strip():
                    raise InvalidModelResponseError("The model returned no completed text response.")
                return answer.strip()

            if round_number == MAX_TOOL_ROUNDS or len(calls) > MAX_CALLS_PER_ROUND:
                raise InvalidModelResponseError("The model exceeded the tool call limit.")

            for item in output:
                if getattr(item, "type", None) == "reasoning":
                    messages.append(_reasoning_item(item))
            for call in calls:
                call_id = getattr(call, "call_id", None)
                name = getattr(call, "name", None)
                arguments = getattr(call, "arguments", None)
                if (
                    not isinstance(call_id, str) or not call_id or len(call_id) > 256
                    or call_id in seen_calls or not isinstance(name, str)
                    or not isinstance(arguments, str)
                ):
                    raise InvalidModelResponseError("The model returned an invalid tool call.")
                seen_calls.add(call_id)
                messages.append({
                    "type": "function_call", "call_id": call_id,
                    "name": name, "arguments": arguments,
                })

            for call in calls:
                messages.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": tool_registry.run(call.name, call.arguments),
                })
            model_input = messages

    raise InvalidModelResponseError("The model exceeded the tool call limit.")
