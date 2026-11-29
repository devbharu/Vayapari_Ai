"""Builds UI artifacts from real query results. The LLM only hints at the view type;
it never produces UI content, so the frontend renders trusted, structured data."""
from __future__ import annotations

from ..sql.executor import QueryResult


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class ArtifactBuilder:
    def from_read(self, result: QueryResult, title: str, view: str) -> dict | None:
        if not result.rows:
            return None
        if len(result.rows) == 1 and len(result.columns) == 1 and _is_number(result.rows[0][0]):
            return {"type": "metric", "title": title, "label": result.columns[0], "value": result.rows[0][0]}
        if view == "bar" and len(result.columns) == 2 and all(_is_number(r[1]) for r in result.rows):
            return {"type": "bar", "title": title, "labels": [str(r[0]) for r in result.rows],
                    "values": [r[1] for r in result.rows], "series": result.columns[1]}
        return {"type": "table", "title": title, "columns": result.columns, "rows": result.rows,
                "truncated": result.truncated}

    def from_changes(self, changes: list[dict], title: str) -> dict | None:
        return {"type": "changes", "title": title, "items": changes} if changes else None

    def from_connector(self, tool_name: str, result: dict, title: str) -> dict | None:
        if not result:
            return None
        if result.get("auth_required") or (tool_name == "connector_connect" and not result.get("connected")):
            return {
                "type": "connect_prompt",
                "title": title or f"Connect {result.get('name') or result.get('connector')}",
                "connector": result.get("connector"),
                "name": result.get("name") or result.get("connector"),
                "auth_url": result.get("auth_url"),
                "configured": result.get("configured", True),
                "message": result.get("error") or result.get("message") or "",
            }
        if tool_name == "connector_search":
            return {
                "type": "connector_search",
                "title": title or "Available integrations",
                "connectors": result.get("connectors") or [],
            }
        if result.get("ok"):
            return {
                "type": "connector_result",
                "title": title or result.get("summary") or "Integration result",
                "connector": result.get("connector"),
                "action": result.get("action"),
                "summary": result.get("summary"),
                "data": result.get("data"),
            }
        return None
