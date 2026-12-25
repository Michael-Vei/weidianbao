"""FastAPI entry point."""

import logging
import re

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from openai import APIStatusError, APITimeoutError
from pydantic import BaseModel, Field

from app.agent import reply_to

load_dotenv()

logger = logging.getLogger(__name__)


def log_chat_error(exc: Exception) -> None:
    """Log diagnostic metadata without exception or response bodies."""
    status = exc.status_code if isinstance(exc, APIStatusError) else None
    request_id = exc.request_id if isinstance(exc, APIStatusError) else None
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id):
        request_id = None
    if isinstance(exc, APITimeoutError):
        summary = "AI provider request timed out"
    elif status == 402:
        summary = "insufficient balance"
    else:
        summary = "AI provider request failed"
    logger.error(
        "Chat failed: type=%s status=%s request_id=%s summary=%s",
        type(exc).__name__,
        status,
        request_id,
        summary,
    )

app = FastAPI(
    title="Weidianbao AI Agent",
    version="0.1.0",
    description="A minimal AI Agent API starter.",
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


class ChatResponse(BaseModel):
    reply: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    try:
        return ChatResponse(reply=reply_to(request.message))
    except APITimeoutError as exc:
        log_chat_error(exc)
        raise HTTPException(status_code=504, detail="The AI provider request timed out.") from exc
    except RuntimeError as exc:
        log_chat_error(exc)
        raise HTTPException(status_code=503, detail="The AI provider is unavailable.") from exc
    except Exception as exc:
        log_chat_error(exc)
        raise HTTPException(
            status_code=502,
            detail="The AI provider request failed. Check server logs.",
        ) from exc
