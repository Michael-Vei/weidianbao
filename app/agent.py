"""Core AI Agent logic."""

import os

from openai import OpenAI


def reply_to(message: str) -> str:
    """Send a user message to the configured OpenAI-compatible model."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise RuntimeError("AI_API_KEY is not configured")

    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("AI_MODEL", "deepseek-flash")
    client = OpenAI(api_key=api_key, base_url=base_url)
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
