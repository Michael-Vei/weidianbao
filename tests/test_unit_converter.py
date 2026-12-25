import json

import pytest

from app.tools import create_default_registry


def convert(value, source, target):
    arguments = json.dumps({"value": value, "from_unit": source, "to_unit": target})
    return json.loads(create_default_registry().run("unit_converter", arguments))


@pytest.mark.parametrize(
    "value,source,target,expected",
    [
        (1, "km", "m", 1000),
        (25, "cm", "mm", 250),
        (1, "mi", "km", 1.609344),
        (12, "in", "ft", 1),
        (1, "lb", "oz", 16),
        (1000, "mg", "g", 1),
        (1, "kg", "g", 1000),
        (0, "C", "F", 32),
        (212, "F", "C", 100),
        (0, "C", "K", 273.15),
        (273.15, "K", "F", 32),
        (32, "F", "K", 273.15),
        (-459.67, "F", "K", 0),
        (0, "K", "C", -273.15),
    ],
)
def test_conversion(value, source, target, expected):
    result = convert(value, source, target)
    assert result["ok"] is True
    assert result["result"]["original"] == {"value": value, "unit": source}
    assert result["result"]["converted"]["unit"] == target
    assert result["result"]["converted"]["value"] == pytest.approx(expected)


@pytest.mark.parametrize(
    "value,source,target,error",
    [
        (1, "m", "kg", "incompatible_units"),
        (1, "C", "m", "incompatible_units"),
        (1, "unknown", "m", "unsupported_unit"),
        (1, "m", "unknown", "unsupported_unit"),
        (-1, "K", "C", "invalid_temperature"),
        (-274, "C", "F", "invalid_temperature"),
        (float("nan"), "m", "km", "invalid_arguments"),
        (float("inf"), "m", "km", "invalid_arguments"),
        (float("-inf"), "m", "km", "invalid_arguments"),
        (1e13, "m", "km", "invalid_arguments"),
    ],
)
def test_conversion_errors(value, source, target, error):
    assert convert(value, source, target) == {"ok": False, "error": error}


def test_unit_names_are_case_insensitive():
    result = convert(32, " f ", "c")
    assert result["result"]["original"]["unit"] == "F"
    assert result["result"]["converted"] == {"value": 0, "unit": "C"}
