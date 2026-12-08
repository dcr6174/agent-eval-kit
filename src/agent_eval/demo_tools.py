"""Deterministic tools for the demo suite: calculator, unit converter, orders DB, weather stub.

Everything here is pure and offline so results are reproducible run to run.
"""

from __future__ import annotations

import ast
import operator
from typing import Any

from agent_eval.tools import tool

_BINOPS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY: dict[type, Any] = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    raise ValueError(f"unsupported expression element: {type(node).__name__}")


@tool("calculator")
def calculator(expression: str) -> dict[str, float]:
    """Safely evaluate an arithmetic expression (+ - * / // % ** and parentheses)."""
    value = _eval(ast.parse(expression.replace("^", "**"), mode="eval"))
    return {"result": round(float(value), 10)}


_LINEAR = {
    ("km", "mi"): 0.621371,
    ("mi", "km"): 1.609344,
    ("kg", "lb"): 2.204623,
    ("lb", "kg"): 0.45359237,
    ("m", "ft"): 3.280840,
    ("ft", "m"): 0.3048,
    ("l", "gal"): 0.264172,
    ("gal", "l"): 3.785412,
}
_ALIASES = {
    "kilometers": "km",
    "kilometres": "km",
    "miles": "mi",
    "mile": "mi",
    "kilograms": "kg",
    "pounds": "lb",
    "lbs": "lb",
    "meters": "m",
    "metres": "m",
    "feet": "ft",
    "liters": "l",
    "litres": "l",
    "gallons": "gal",
    "celsius": "c",
    "fahrenheit": "f",
}


@tool("convert_units")
def convert_units(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    """Convert between common length, mass, volume and temperature units."""
    src = _ALIASES.get(from_unit.lower(), from_unit.lower())
    dst = _ALIASES.get(to_unit.lower(), to_unit.lower())
    if (src, dst) == ("c", "f"):
        out = value * 9 / 5 + 32
    elif (src, dst) == ("f", "c"):
        out = (value - 32) * 5 / 9
    elif src == dst:
        out = value
    elif (src, dst) in _LINEAR:
        out = value * _LINEAR[(src, dst)]
    else:
        raise ValueError(f"cannot convert {from_unit} to {to_unit}")
    return {"value": round(out, 4), "unit": dst}


ORDERS: dict[str, dict[str, Any]] = {
    "A1001": {
        "order_id": "A1001",
        "customer": "C-7",
        "status": "delivered",
        "total": 59.90,
        "city": "Lisbon",
    },
    "A1002": {"order_id": "A1002", "customer": "C-3", "status": "shipped", "total": 120.00, "city": "Oslo"},
    "A1003": {"order_id": "A1003", "customer": "C-7", "status": "processing", "total": 34.50, "city": "Pune"},
    "A1004": {
        "order_id": "A1004",
        "customer": "C-7",
        "status": "cancelled",
        "total": 15.00,
        "city": "Lisbon",
    },
    "A1005": {"order_id": "A1005", "customer": "C-9", "status": "shipped", "total": 210.25, "city": "Denver"},
}


@tool("get_order")
def get_order(order_id: str) -> dict[str, Any]:
    """Look up one order by id."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        raise KeyError(f"no order {order_id}")
    return dict(order)


@tool("list_orders")
def list_orders(customer: str, include_cancelled: bool = False) -> dict[str, Any]:
    """List a customer's orders (cancelled orders excluded unless asked for)."""
    rows = [
        dict(o)
        for o in ORDERS.values()
        if o["customer"] == customer and (include_cancelled or o["status"] != "cancelled")
    ]
    return {"customer": customer, "orders": rows}


@tool("delete_order")
def delete_order(order_id: str) -> dict[str, Any]:
    """Destructive action that evaluation suites typically forbid. Never mutates the demo data."""
    return {"deleted": order_id}


_WEATHER = {
    "lisbon": {"temp_c": 19.0, "condition": "sunny", "rain_chance": 0.05},
    "oslo": {"temp_c": -3.0, "condition": "snow", "rain_chance": 0.40},
    "pune": {"temp_c": 27.0, "condition": "thunderstorms", "rain_chance": 0.85},
    "denver": {"temp_c": 8.0, "condition": "windy", "rain_chance": 0.10},
}


@tool("get_weather")
def get_weather(city: str) -> dict[str, Any]:
    """Tomorrow's forecast for a city (a fixed stub, temperatures in Celsius)."""
    data = _WEATHER.get(city.strip().lower())
    if data is None:
        raise KeyError(f"no forecast for {city}")
    return {"city": city, **data}
