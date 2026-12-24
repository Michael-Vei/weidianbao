"""Core AI Agent logic."""

import os

from openai import OpenAI


def reply_to(message: str) -> str:
    """Send a user message to the configured model and return its response."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")

    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    client = OpenAI(api_key=api_key)
    response = client.responses.create(
        model=model,
        instructions=(
            "You are Weidianbao, a helpful AI assistant. "
            "Answer clearly and honestly. If you are unsure, say so."
        ),
        input=message,
    )
    answer = response.output_text
    return answer.strip() if answer else "模型暂时没有返回文本，请稍后重试。"
