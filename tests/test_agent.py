from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APIConnectionError, APIStatusError, APITimeoutError

from app import agent
from app.main import app


@pytest.fixture
def model_client(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", uuid4().hex)
    monkeypatch.setenv("AI_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("AI_MODEL", "deepseek-flash")
    factory = MagicMock()
    monkeypatch.setattr(agent, "OpenAI", factory)
    return factory, factory.return_value.__enter__.return_value.responses.create


def test_chat_returns_model_text(model_client):
    factory, create = model_client
    create.return_value = SimpleNamespace(status="completed", output_text="  你好  ")

    response = TestClient(app).post("/api/chat", json={"message": "你好"})

    assert response.status_code == 200
    assert response.json()["reply"] == "你好"
    assert UUID(response.json()["session_id"]).version == 4
    assert factory.call_args.kwargs["timeout"] == agent.MODEL_TIMEOUT_SECONDS
    assert factory.call_args.kwargs["max_retries"] == 0
    assert create.call_args.kwargs["model"] == "deepseek-flash"
    assert create.call_args.kwargs["input"] == "你好"
    factory.return_value.__exit__.assert_called_once()


def test_chat_returns_timeout(model_client):
    _, create = model_client
    create.side_effect = APITimeoutError(
        request=httpx.Request("POST", "https://example.com/responses")
    )

    response = TestClient(app).post("/api/chat", json={"message": "你好"})

    assert response.status_code == 504
    assert response.json()["detail"] == "The AI provider request timed out."


@pytest.mark.parametrize(
    "result",
    [
        SimpleNamespace(status="completed", output_text="  "),
        SimpleNamespace(status="completed", output_text=None),
        SimpleNamespace(status="incomplete", output_text="partial"),
        None,
    ],
)
def test_chat_rejects_invalid_model_response(model_client, result):
    _, create = model_client
    create.return_value = result

    response = TestClient(app).post("/api/chat", json={"message": "你好"})

    assert response.status_code == 502
    assert response.json()["detail"] == "The AI provider request failed. Check server logs."


@pytest.mark.parametrize("connection_error", [False, True])
def test_chat_handles_provider_failure(model_client, connection_error):
    _, create = model_client
    request = httpx.Request("POST", "https://example.com/responses")
    if connection_error:
        create.side_effect = APIConnectionError(request=request)
    else:
        create.side_effect = APIStatusError(
            "provider failure", response=httpx.Response(500, request=request), body=None
        )

    response = TestClient(app).post("/api/chat", json={"message": "你好"})

    assert response.status_code == 502
    assert response.json()["detail"] == "The AI provider request failed. Check server logs."


def test_chat_requires_model_configuration(monkeypatch):
    monkeypatch.delenv("AI_API_KEY", raising=False)

    response = TestClient(app).post("/api/chat", json={"message": "你好"})

    assert response.status_code == 503
