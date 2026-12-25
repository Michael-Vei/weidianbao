"""Core AI Agent logic."""

import os

from openai import OpenAI

MODEL_TIMEOUT_SECONDS = 30.0


class InvalidModelResponseError(Exception):
    """The provider returned no usable completed text response."""


def reply_to(message: str) -> str:
    """Send a user message to the configured OpenAI-compatible model."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise RuntimeError("AI_API_KEY is not configured")

    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("AI_MODEL", "deepseek-flash")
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
            input=message,
        )
    status = getattr(response, "status", None)
    answer = getattr(response, "output_text", None)
    if status not in (None, "completed") or not isinstance(answer, str) or not answer.strip():
        raise InvalidModelResponseError("The model returned no completed text response.")
    return answer.strip()
