"""Core AI Agent logic."""

import os

from openai import OpenAI

MODEL_TIMEOUT_SECONDS = 30.0


class InvalidModelResponseError(Exception):
    """The provider returned no usable completed text response."""


def reply_to(message: str, history: list[dict[str, str]] | None = None) -> str:
    """Send the current message and optional conversation history to the model."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise RuntimeError("AI_API_KEY is not configured")

    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("AI_MODEL", "deepseek-flash")
    model_input = [*history, {"role": "user", "content": message}] if history else message
    with OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=MODEL_TIMEOUT_SECONDS,
        max_retries=0,
    ) as client:
        response = client.responses.create(
            model=model,
            instructions=(
                "You are Weidianbao, a helpful AI assistant. "
                "Answer clearly and honestly. If you are unsure, say so."
            ),
            input=model_input,
        )
    status = getattr(response, "status", None)
    answer = getattr(response, "output_text", None)
    if status not in (None, "completed") or not isinstance(answer, str) or not answer.strip():
        raise InvalidModelResponseError("The model returned no completed text response.")
    return answer.strip()
