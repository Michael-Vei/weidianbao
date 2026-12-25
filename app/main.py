"""FastAPI entry point."""

import logging
import re
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from openai import APIStatusError, APITimeoutError
from pydantic import BaseModel, ConfigDict, Field

from app.agent import reply_to
from app.sessions import (
    SessionConflictError,
    SessionNotFoundError,
    SessionStorageError,
    load_messages,
    save_turn,
)

load_dotenv()

logger = logging.getLogger(__name__)

# Emit tool execution summaries when running with the default server logging setup.
tool_logger = logging.getLogger("app.tools")
if tool_logger.level == logging.NOTSET:
    tool_logger.setLevel(logging.INFO)
if not tool_logger.hasHandlers():
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    tool_logger.addHandler(handler)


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
    session_id: UUID | None = None


class ChatResponse(BaseModel):
    reply: str
    session_id: UUID


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class SessionHistoryResponse(BaseModel):
    session_id: UUID
    messages: list[MessageResponse]


@app.exception_handler(SessionNotFoundError)
async def session_not_found(_request: Request, _exc: SessionNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "Session not found."})


@app.exception_handler(SessionConflictError)
async def session_conflict(_request: Request, _exc: SessionConflictError) -> JSONResponse:
    return JSONResponse(
        status_code=409, content={"detail": "Session changed. Please retry the request."}
    )


@app.exception_handler(SessionStorageError)
async def session_storage_error(_request: Request, _exc: SessionStorageError) -> JSONResponse:
    logger.error("Session storage is unavailable.")
    return JSONResponse(status_code=500, content={"detail": "Session storage is unavailable."})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or uuid4()
    try:
        history = load_messages(session_id) if request.session_id else []
        if history:
            reply = reply_to(
                request.message,
                history=[{"role": item.role, "content": item.content} for item in history],
            )
        else:
            reply = reply_to(request.message)
        save_turn(
            session_id,
            request.message,
            reply,
            create=request.session_id is None,
            expected_last_id=history[-1].id if history else 0,
        )
        return ChatResponse(reply=reply, session_id=session_id)
    except (SessionNotFoundError, SessionConflictError, SessionStorageError):
        raise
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


@app.get("/api/sessions/{session_id}/messages", response_model=SessionHistoryResponse)
def session_history(session_id: UUID) -> SessionHistoryResponse:
    return SessionHistoryResponse(
        session_id=session_id,
        messages=[MessageResponse.model_validate(item) for item in load_messages(session_id)],
    )
