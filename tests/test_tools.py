import copy
import json
import logging
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import agent
from app.main import app
from app.tools import (
    TimeArguments,
    ToolDefinition,
    ToolRegistry,
    create_default_registry,
)


def test_registry_exposes_schemas_and_rejects_duplicates():
    registry = create_default_registry()
    schemas = {item["name"]: item for item in registry.schemas()}
    assert set(schemas) == {"get_current_time", "calculator", "unit_converter"}
    assert schemas["calculator"]["parameters"]["required"] == ["expression"]
    assert schemas["get_current_time"]["parameters"]["additionalProperties"] is False

    tool = ToolDefinition("sample", "Sample tool", TimeArguments, lambda _: {})
    registry.register(tool)
    with pytest.raises(ValueError):
        registry.register(tool)


def test_registered_tools_execute_and_log_metadata(caplog):
    registry = create_default_registry()
    with caplog.at_level(logging.INFO, logger="app.tools"):
        clock = json.loads(registry.run("get_current_time", "{}"))
        result = json.loads(registry.run("calculator", '{"expression":"(2 + 3) * 4"}'))
    assert datetime.fromisoformat(clock["result"]["utc"]).tzinfo
    assert result == {"ok": True, "result": {"value": 20}}
    assert "name=calculator outcome=success" in caplog.text
    assert "(2 + 3) * 4" not in caplog.text


@pytest.mark.parametrize(
    "name,arguments,error",
    [
        ("missing", "{}", "unknown_tool"),
        ("calculator", "{", "invalid_arguments"),
        ("calculator", '{"expression":42}', "invalid_arguments"),
        ("get_current_time", '{"extra":true}', "invalid_arguments"),
        ("calculator", '{"expression":"1 / 0"}', "invalid_expression"),
        ("calculator", '{"expression":"abc"}', "invalid_expression"),
        ("calculator", '{"expression":"999999999999 * 999999999999"}', "invalid_expression"),
    ],
)
def test_tool_errors(name, arguments, error):
    result = json.loads(create_default_registry().run(name, arguments))
    assert result == {"ok": False, "error": error}


def test_tool_execution_failure_is_reported():
    def fail(_arguments):
        raise RuntimeError("example failure")

    registry = ToolRegistry()
    registry.register(ToolDefinition("failing", "Fail for test", TimeArguments, fail))
    assert json.loads(registry.run("failing", "{}")) == {
        "ok": False,
        "error": "execution_failed",
    }


def call(name, arguments, call_id="call_1"):
    return SimpleNamespace(type="function_call", name=name, arguments=arguments, call_id=call_id)


def response(*output, text=""):
    return SimpleNamespace(status="completed", output=list(output), output_text=text)


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", uuid4().hex)
    factory = MagicMock()
    monkeypatch.setattr(agent, "OpenAI", factory)
    return factory.return_value.__enter__.return_value.responses.create


def test_agent_returns_tool_results_to_model(model):
    requests = []
    answers = iter([
        response(call("calculator", '{"expression":"2 + 3"}')),
        response(text="结果是 5"),
    ])

    def generate(**kwargs):
        requests.append(copy.deepcopy(kwargs))
        return next(answers)

    model.side_effect = generate
    assert agent.reply_to("计算 2 + 3") == "结果是 5"
    assert {tool["name"] for tool in requests[0]["tools"]} == {
        "get_current_time", "calculator", "unit_converter"
    }
    items = requests[1]["input"]
    assert items[0] == {"role": "user", "content": "计算 2 + 3"}
    assert items[1]["type"] == "function_call"
    assert items[2]["type"] == "function_call_output"
    assert items[2]["call_id"] == "call_1"
    assert json.loads(items[2]["output"])["result"]["value"] == 5


def test_agent_passes_tool_error_to_model(model):
    model.side_effect = [
        response(call("calculator", '{"expression":"1 / 0"}')),
        response(text="无法除以零"),
    ]
    assert agent.reply_to("计算") == "无法除以零"
    output = model.call_args.kwargs["input"][-1]["output"]
    assert json.loads(output) == {"ok": False, "error": "invalid_expression"}


def test_agent_replays_reasoning_and_multiple_calls(model):
    reasoning = SimpleNamespace(
        type="reasoning",
        model_dump=lambda **_: {"type": "reasoning", "content": "Use both tools."},
    )
    model.side_effect = [
        response(
            call("calculator", '{"expression":"3 * 4"}', "call_a"),
            reasoning,
            call("get_current_time", "{}", "call_b"),
        ),
        response(text="完成"),
    ]
    assert agent.reply_to("计算并获取时间") == "完成"
    items = model.call_args.kwargs["input"]
    assert items[1]["type"] == "reasoning"
    assert [item["call_id"] for item in items if item.get("type") == "function_call"] == [
        "call_a", "call_b"
    ]
    outputs = [item for item in items if item.get("type") == "function_call_output"]
    assert [item["call_id"] for item in outputs] == ["call_a", "call_b"]
    assert json.loads(outputs[0]["output"])["result"]["value"] == 12
    assert json.loads(outputs[1]["output"])["ok"] is True


def test_agent_rejects_duplicate_call_ids(model):
    model.return_value = response(
        call("get_current_time", "{}", "same"),
        call("calculator", '{"expression":"1 + 1"}', "same"),
    )
    with pytest.raises(agent.InvalidModelResponseError):
        agent.reply_to("计算并获取时间")


def test_agent_limits_tool_rounds(model):
    model.side_effect = [
        response(call("get_current_time", "{}", f"call_{i}"))
        for i in range(agent.MAX_TOOL_ROUNDS + 1)
    ]
    with pytest.raises(agent.InvalidModelResponseError):
        agent.reply_to("现在几点")


def test_tool_calls_work_in_later_session_turns(model):
    requests = []
    answers = iter([
        response(text="你好"),
        response(call("calculator", '{"expression":"6 * 7"}')),
        response(text="结果是 42"),
    ])

    def generate(**kwargs):
        requests.append(copy.deepcopy(kwargs["input"]))
        return next(answers)

    model.side_effect = generate
    client = TestClient(app)
    first = client.post("/api/chat", json={"message": "你好"}).json()
    second = client.post(
        "/api/chat", json={"message": "算一下 6 * 7", "session_id": first["session_id"]}
    )
    assert second.status_code == 200
    assert second.json()["reply"] == "结果是 42"
    assert requests[1] == [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好"},
        {"role": "user", "content": "算一下 6 * 7"},
    ]
    history = client.get(f"/api/sessions/{first['session_id']}/messages").json()["messages"]
    assert [item["content"] for item in history] == [
        "你好", "你好", "算一下 6 * 7", "结果是 42"
    ]
