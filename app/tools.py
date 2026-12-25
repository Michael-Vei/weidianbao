"""Registered, locally executed tools for the model."""

import ast
import json
import logging
import math
import operator
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

logger = logging.getLogger(__name__)


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TimeArguments(ToolArguments):
    pass


class CalculatorArguments(ToolArguments):
    expression: str = Field(description="Arithmetic expression using numbers, +, -, *, /, %, and parentheses.")

    @field_validator("expression")
    @classmethod
    def check_length(cls, value: str) -> str:
        if not 1 <= len(value) <= 200:
            raise ValueError("Expression length is invalid.")
        return value


class ToolInputError(Exception):
    """The tool cannot process the supplied arguments."""


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    arguments: type[ToolArguments]
    execute: Callable[[Any], Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", tool.name):
            raise ValueError("Invalid tool name.")
        if tool.name in self._tools:
            raise ValueError("Tool is already registered.")
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.arguments.model_json_schema(),
            }
            for tool in self._tools.values()
        ]

    def run(self, name: str, arguments: str) -> str:
        start = time.monotonic()
        tool = self._tools.get(name)
        outcome = "unknown_tool"
        try:
            if tool is None:
                result = {"ok": False, "error": outcome}
            elif not isinstance(arguments, str) or len(arguments) > 4096:
                outcome = "invalid_arguments"
                result = {"ok": False, "error": outcome}
            else:
                try:
                    parsed = tool.arguments.model_validate_json(arguments)
                except ValidationError:
                    outcome = "invalid_arguments"
                    result = {"ok": False, "error": outcome}
                else:
                    try:
                        value = tool.execute(parsed)
                        result = {"ok": True, "result": value}
                        json.dumps(result, allow_nan=False)
                        outcome = "success"
                    except ToolInputError:
                        outcome = "invalid_expression"
                        result = {"ok": False, "error": outcome}
                    except Exception:
                        outcome = "execution_failed"
                        result = {"ok": False, "error": outcome}
            return json.dumps(result, ensure_ascii=False, allow_nan=False)
        finally:
            logger.info(
                "Tool execution: name=%s outcome=%s duration_ms=%.1f",
                tool.name if tool else "unknown",
                outcome,
                (time.monotonic() - start) * 1000,
            )


def get_current_time(_arguments: TimeArguments) -> dict[str, str]:
    return {"utc": datetime.now(timezone.utc).isoformat()}


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_MAX_NUMBER = 10**12


def calculator(arguments: CalculatorArguments) -> dict[str, int | float]:
    expression = arguments.expression.strip()
    if not re.fullmatch(r"[0-9\s()+\-*/%.]+", expression):
        raise ToolInputError
    try:
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 64:
            raise ToolInputError

        def calculate(node: ast.AST, depth: int = 0) -> int | float:
            if depth > 12:
                raise ToolInputError
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                value = node.value
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = calculate(node.operand, depth + 1)
                if isinstance(node.op, ast.USub):
                    value = -value
            elif isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
                value = _OPERATORS[type(node.op)](
                    calculate(node.left, depth + 1), calculate(node.right, depth + 1)
                )
            else:
                raise ToolInputError
            if abs(value) > _MAX_NUMBER or not math.isfinite(value):
                raise ToolInputError
            return value

        return {"value": calculate(tree.body)}
    except (SyntaxError, ArithmeticError, ValueError, RecursionError) as exc:
        raise ToolInputError from exc


def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        "get_current_time", "Get the current time in UTC.", TimeArguments, get_current_time
    ))
    registry.register(ToolDefinition(
        "calculator", "Calculate a basic arithmetic expression.", CalculatorArguments, calculator
    ))
    return registry


tool_registry = create_default_registry()
