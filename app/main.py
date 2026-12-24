"""FastAPI entry point."""

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.agent import reply_to

load_dotenv()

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
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        # Avoid returning provider internals or secrets to API clients.
        raise HTTPException(
            status_code=502,
            detail="The AI provider request failed. Check server logs.",
        ) from exc
