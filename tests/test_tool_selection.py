from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app import agent


@pytest.mark.parametrize(
    "configured,expected",
    [
        (None, ["get_current_time", "calculator", "unit_converter"]),
        ("calculator", ["calculator"]),
        (" get_current_time, unknown, get_current_time ", ["get_current_time"]),
        ("", []),
        ("  ", []),
        ("unknown", []),
    ],
)
def test_model_tool_descriptions_follow_configuration(monkeypatch, configured, expected):
    monkeypatch.setenv("AI_API_KEY", uuid4().hex)
    if configured is None:
        monkeypatch.delenv("WEIDIANBAO_ENABLED_TOOLS", raising=False)
    else:
        monkeypatch.setenv("WEIDIANBAO_ENABLED_TOOLS", configured)
    factory = MagicMock()
    monkeypatch.setattr(agent, "OpenAI", factory)
    create = factory.return_value.__enter__.return_value.responses.create
    create.return_value = SimpleNamespace(status="completed", output_text="收到")

    assert agent.reply_to("你好") == "收到"
    options = create.call_args.kwargs
    if expected:
        assert [tool["name"] for tool in options["tools"]] == expected
    else:
        assert "tools" not in options
