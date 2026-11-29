"""Connector registry and keyword search across connectors & actions."""
from __future__ import annotations

from typing import Any

from .base import BaseConnector


class ConnectorRegistry:
    def __init__(self):
        self._connectors: dict[str, BaseConnector] = {}

    def register(self, connector: BaseConnector) -> None:
        self._connectors[connector.slug] = connector

    def get(self, slug: str) -> BaseConnector | None:
        return self._connectors.get(slug)

    def all(self) -> list[BaseConnector]:
        return list(self._connectors.values())

    def search(self, query: str = "") -> list[dict[str, Any]]:
        tokens = [t.strip().lower() for t in (query or "").replace("_", " ").split() if t.strip()]
        scored: list[tuple[int, dict[str, Any]]] = []
        for connector in self._connectors.values():
            desc = connector.describe()
            if not tokens:
                scored.append((1, desc))
                continue
            haystack = " ".join([
                connector.slug,
                connector.name,
                connector.description,
                connector.category,
                *(f"{a.slug} {a.name} {a.description}" for a in connector.actions().values()),
            ]).lower()
            score = sum(1 for tok in tokens if tok in haystack)
            if score > 0:
                scored.append((score, desc))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored]
