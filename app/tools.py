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
from typing import Any, Callable, Literal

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


class UnitConverterArguments(ToolArguments):
    value: float = Field(
        ge=-1e12, le=1e12, allow_inf_nan=False, description="Finite value to convert."
    )
    from_unit: str = Field(min_length=1, max_length=16)
    to_unit: str = Field(min_length=1, max_length=16)


class ToolInputError(Exception):
    """The tool cannot process the supplied arguments."""


class UnitConversionError(ToolInputError):
    def __init__(
        self, code: Literal["unsupported_unit", "incompatible_units", "invalid_temperature"]
    ) -> None:
        self.code = code
        super().__init__(code)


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
                    except UnitConversionError as exc:
                        outcome = exc.code
                        result = {"ok": False, "error": outcome}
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


_LENGTH_IN_METERS = {
    "mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
    "in": 0.0254, "ft": 0.3048, "mi": 1609.344,
}
_WEIGHT_IN_KILOGRAMS = {
    "mg": 0.000001, "g": 0.001, "kg": 1.0, "oz": 0.028349523125, "lb": 0.45359237,
}
_TEMPERATURE_MINIMUM = {"C": -273.15, "F": -459.67, "K": 0.0}
_UNIT_NAMES = {
    **{unit: unit for unit in (*_LENGTH_IN_METERS, *_WEIGHT_IN_KILOGRAMS)},
    **{unit.lower(): unit for unit in _TEMPERATURE_MINIMUM},
}


def unit_converter(arguments: UnitConverterArguments) -> dict[str, dict[str, float | str]]:
    source = _UNIT_NAMES.get(arguments.from_unit.strip().lower())
    target = _UNIT_NAMES.get(arguments.to_unit.strip().lower())
    if source is None or target is None:
        raise UnitConversionError("unsupported_unit")

    value = arguments.value
    if source in _TEMPERATURE_MINIMUM and target in _TEMPERATURE_MINIMUM:
        if value < _TEMPERATURE_MINIMUM[source]:
            raise UnitConversionError("invalid_temperature")
        if source == target:
            converted = value
        else:
            if value == _TEMPERATURE_MINIMUM[source]:
                celsius = -273.15
            elif source == "C":
                celsius = value
            elif source == "F":
                celsius = (value - 32) * 5 / 9
            else:
                celsius = value - 273.15
            converted = (
                celsius if target == "C"
                else celsius * 9 / 5 + 32 if target == "F"
                else max(0.0, celsius + 273.15)
            )
    else:
        for factors in (_LENGTH_IN_METERS, _WEIGHT_IN_KILOGRAMS):
            if source in factors and target in factors:
                converted = value * factors[source] / factors[target]
                break
        else:
            raise UnitConversionError("incompatible_units")
    return {
        "original": {"value": value, "unit": source},
        "converted": {"value": converted, "unit": target},
    }


def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        "get_current_time", "Get the current time in UTC.", TimeArguments, get_current_time
    ))
    registry.register(ToolDefinition(
        "calculator", "Calculate a basic arithmetic expression.", CalculatorArguments, calculator
    ))
    registry.register(ToolDefinition(
        "unit_converter",
        "Convert between supported length, weight, or temperature units. "
        "Length: mm, cm, m, km, in, ft, mi. Weight: mg, g, kg, oz, lb. Temperature: C, F, K.",
        UnitConverterArguments,
        unit_converter,
    ))
    return registry


tool_registry = create_default_registry()
