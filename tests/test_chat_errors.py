import logging

import httpx
from fastapi.testclient import TestClient
from openai import APIStatusError

from app import main

client = TestClient(main.app)


def test_provider_failure_logs_metadata_and_returns_generic_error(monkeypatch, caplog):
    response = httpx.Response(
        402,
        request=httpx.Request("POST", "https://example.com/responses"),
        headers={"x-request-id": "req-test-123"},
    )

    def fail(_message):
        raise APIStatusError("private provider details", response=response, body=None)

    monkeypatch.setattr(main, "reply_to", fail)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        result = client.post("/api/chat", json={"message": "private user message"})

    assert result.status_code == 502
    assert result.json()["detail"] == "The AI provider request failed. Check server logs."
    assert "type=APIStatusError status=402 request_id=req-test-123" in caplog.text
    assert "insufficient balance" in caplog.text
    assert "private provider details" not in caplog.text
    assert "private user message" not in caplog.text


def test_runtime_error_returns_generic_error(monkeypatch, caplog):
    def fail(_message):
        raise RuntimeError("private internal details")

    monkeypatch.setattr(main, "reply_to", fail)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        result = client.post("/api/chat", json={"message": "hello"})

    assert result.status_code == 503
    assert result.json()["detail"] == "The AI provider is unavailable."
    assert "type=RuntimeError" in caplog.text
    assert "private internal details" not in caplog.text
