from __future__ import annotations

from agent_eval import demo_tools
from agent_eval.schema import validate
from agent_eval.tools import ToolRegistry, tool


def test_schema_validator_core_keywords():
    schema = {
        "type": "object",
        "properties": {
            "n": {"type": "integer", "minimum": 0},
            "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
            "kind": {"enum": ["a", "b"]},
        },
        "required": ["n"],
    }
    assert validate({"n": 1, "tags": ["x"], "kind": "a"}, schema) == []
    errs = validate({"n": -1, "tags": ["x", 2, "z"], "kind": "c"}, schema)
    assert len(errs) == 4
    assert validate({"n": True}, schema)  # bools are not integers
    assert validate(3.0, {"type": "integer"}) == []
    assert validate("x", {"type": ["string", "null"]}) == []


def test_registry_loads_decorated_tools_and_validates_args():
    reg = ToolRegistry.load("agent_eval.demo_tools")
    assert {"calculator", "convert_units", "get_order", "list_orders", "get_weather"} <= set(reg.names())
    schema = {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}
    assert reg.call("calculator", {"expression": "2 ^ 10"}, schema).result == {"result": 1024.0}
    bad = reg.call("calculator", {}, schema)
    assert not bad.ok and "expression" in bad.error
    assert "unknown tool" in reg.call("nope", {}).error


def test_tool_exceptions_become_errors_not_crashes():
    reg = ToolRegistry.from_module(demo_tools)
    out = reg.call("calculator", {"expression": "__import__('os')"})
    assert not out.ok and "unsupported" in out.error
    assert "KeyError" in reg.call("get_order", {"order_id": "Z9999"}).error
    assert "bad arguments" in reg.call("get_order", {"wrong": 1}).error


def test_registry_from_file(tmp_path):
    f = tmp_path / "mytools.py"
    f.write_text("from agent_eval.tools import tool\n\n@tool('echo')\ndef echo(x):\n    return x\n")
    reg = ToolRegistry.load("mytools.py", base_dir=tmp_path)
    assert reg.call("echo", {"x": 5}).result == 5


def test_demo_tools_values():
    assert demo_tools.convert_units(100, "fahrenheit", "celsius")["value"] == 37.7778
    assert demo_tools.convert_units(42.195, "km", "mi")["value"] == 26.2187
    assert len(demo_tools.list_orders("C-7")["orders"]) == 2
    assert len(demo_tools.list_orders("C-7", include_cancelled=True)["orders"]) == 3


def test_tool_decorator_default_name():
    @tool()
    def ping():
        return "pong"

    assert ping.__agent_eval_tool__ == "ping"  # type: ignore[attr-defined]
