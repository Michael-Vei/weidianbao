from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app import agent, main, sessions

client = TestClient(main.app)


@pytest.fixture
def conversation(monkeypatch):
    calls = []

    def reply(message, history=None):
        calls.append((message, history))
        return f"回复：{message}"

    monkeypatch.setattr(main, "reply_to", reply)
    return calls


def test_first_message_creates_session_and_history(conversation):
    response = client.post("/api/chat", json={"message": "你好"})

    assert response.status_code == 200
    session_id = response.json()["session_id"]
    assert UUID(session_id).version == 4
    assert response.json()["reply"] == "回复：你好"
    assert conversation == [("你好", None)]

    history = client.get(f"/api/sessions/{session_id}/messages")
    assert history.status_code == 200
    assert history.json()["session_id"] == session_id
    messages = history.json()["messages"]
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "你好"),
        ("assistant", "回复：你好"),
    ]
    assert all(m["session_id"] == session_id for m in messages)
    assert all(datetime.fromisoformat(m["created_at"]).tzinfo for m in messages)


def test_followup_passes_only_session_history(conversation):
    first = client.post("/api/chat", json={"message": "第一轮"}).json()["session_id"]
    response = client.post("/api/chat", json={"message": "第二轮", "session_id": first})

    assert response.status_code == 200
    assert response.json()["session_id"] == first
    assert conversation[-1] == (
        "第二轮",
        [
            {"role": "user", "content": "第一轮"},
            {"role": "assistant", "content": "回复：第一轮"},
        ],
    )
    messages = client.get(f"/api/sessions/{first}/messages").json()["messages"]
    assert [m["content"] for m in messages] == ["第一轮", "回复：第一轮", "第二轮", "回复：第二轮"]


def test_sessions_are_isolated(conversation):
    first = client.post("/api/chat", json={"message": "会话甲"}).json()["session_id"]
    second = client.post("/api/chat", json={"message": "会话乙"}).json()["session_id"]
    assert first != second

    client.post("/api/chat", json={"message": "甲继续", "session_id": first})
    assert conversation[-1][1] == [
        {"role": "user", "content": "会话甲"},
        {"role": "assistant", "content": "回复：会话甲"},
    ]
    first_messages = client.get(f"/api/sessions/{first}/messages").json()["messages"]
    second_messages = client.get(f"/api/sessions/{second}/messages").json()["messages"]
    assert all("会话乙" not in m["content"] for m in first_messages)
    assert [m["content"] for m in second_messages] == ["会话乙", "回复：会话乙"]


@pytest.mark.parametrize("session_id,expected", [("invalid-id", 422), (str(uuid4()), 404)])
def test_invalid_or_unknown_session_is_rejected(conversation, session_id, expected):
    chat = client.post("/api/chat", json={"message": "你好", "session_id": session_id})
    history = client.get(f"/api/sessions/{session_id}/messages")
    assert chat.status_code == expected
    assert history.status_code == expected
    assert conversation == []


def test_failed_turn_is_not_saved(conversation, monkeypatch):
    session_id = client.post("/api/chat", json={"message": "第一轮"}).json()["session_id"]

    def fail(_message, history=None):
        raise ValueError("provider failed")

    monkeypatch.setattr(main, "reply_to", fail)
    response = client.post("/api/chat", json={"message": "失败轮", "session_id": session_id})
    assert response.status_code == 502
    messages = client.get(f"/api/sessions/{session_id}/messages").json()["messages"]
    assert len(messages) == 2


def test_concurrent_change_returns_conflict(conversation, monkeypatch):
    session_id = client.post("/api/chat", json={"message": "第一轮"}).json()["session_id"]
    session_uuid = UUID(session_id)
    last_id = sessions.load_messages(session_uuid)[-1].id

    def concurrent_reply(_message, history=None):
        sessions.save_turn(session_uuid, "其他请求", "其他回复", create=False, expected_last_id=last_id)
        return "过时回复"

    monkeypatch.setattr(main, "reply_to", concurrent_reply)
    response = client.post("/api/chat", json={"message": "当前请求", "session_id": session_id})
    assert response.status_code == 409
    messages = client.get(f"/api/sessions/{session_id}/messages").json()["messages"]
    assert [m["content"] for m in messages] == ["第一轮", "回复：第一轮", "其他请求", "其他回复"]


def test_agent_sends_history_to_model(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", uuid4().hex)
    factory = MagicMock()
    monkeypatch.setattr(agent, "OpenAI", factory)
    create = factory.return_value.__enter__.return_value.responses.create
    create.return_value = SimpleNamespace(status="completed", output_text="收到")
    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀"},
    ]

    assert agent.reply_to("继续", history=history) == "收到"
    assert create.call_args.kwargs["input"] == [
        *history,
        {"role": "user", "content": "继续"},
    ]
