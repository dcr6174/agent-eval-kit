"""Cost estimation from a user-edited price table.

Prices are per million tokens. The repo ships ``pricing.example.yaml`` with
placeholder numbers only - copy it, fill in your provider's current published
prices, and pass it with ``--prices``. Nothing here claims what any model costs.

Format::

    currency: USD
    models:
      my-model-id: {input_per_mtok: 1.00, output_per_mtok: 5.00}
    default: {input_per_mtok: 0.0, output_per_mtok: 0.0}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Price:
    input_per_mtok: float = 0.0
    output_per_mtok: float = 0.0


@dataclass
class PriceTable:
    models: dict[str, Price] = field(default_factory=dict)
    default: Price | None = None
    currency: str = "USD"

    def price_for(self, model: str) -> Price | None:
        if model in self.models:
            return self.models[model]
        # longest prefix match lets "gpt-x" cover "gpt-x-2026-01-01" style ids
        prefixes = [k for k in self.models if model.startswith(k)]
        if prefixes:
            return self.models[max(prefixes, key=len)]
        return self.default

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        price = self.price_for(model)
        if price is None:
            return 0.0
        return (input_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok) / 1_000_000

    def has(self, model: str) -> bool:
        return self.price_for(model) is not None


def _price(raw: Any, where: str) -> Price:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: expected a mapping with input_per_mtok/output_per_mtok")
    try:
        p = Price(float(raw.get("input_per_mtok", 0.0)), float(raw.get("output_per_mtok", 0.0)))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{where}: prices must be numbers") from exc
    if p.input_per_mtok < 0 or p.output_per_mtok < 0:
        raise ValueError(f"{where}: prices must be non-negative")
    return p


def parse_prices(data: dict[str, Any]) -> PriceTable:
    models = {str(k): _price(v, f"models.{k}") for k, v in (data.get("models") or {}).items()}
    default = _price(data["default"], "default") if data.get("default") is not None else None
    return PriceTable(models=models, default=default, currency=str(data.get("currency", "USD")))


def load_prices(path: str | Path | None) -> PriceTable:
    if path is None:
        return PriceTable()
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return parse_prices(data)
