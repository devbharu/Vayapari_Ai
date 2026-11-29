"""Turns raw LLM text into a validated Plan. LLM output is untrusted input."""
from __future__ import annotations

import json
import re

from ..sql.executor import Statement
from .models import Plan, PlanKind

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
ALLOWED_META_TOOLS = frozenset({"connector_search", "connector_connect", "connector_execute"})


class PlanError(Exception):
    pass


def extract_json(raw: str) -> dict:
    text = _FENCE.sub("", (raw or "").strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise PlanError("No JSON object found.")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise PlanError(f"Invalid JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise PlanError("Top-level JSON must be an object.")
    return value


class PlanParser:
    def parse(self, raw: str) -> Plan:
        data = extract_json(raw)
        try:
            kind = PlanKind(data.get("kind"))
        except ValueError as exc:
            raise PlanError("'kind' must be read, write, tool, chat or clarify.") from exc
        message = str(data.get("message") or "")
        continue_planning = str(data.get("next") or "").lower() == "continue"
        if kind in (PlanKind.CHAT, PlanKind.CLARIFY):
            return Plan(kind, (), message)
        if kind is PlanKind.TOOL:
            tool_name = str(data.get("tool") or "").strip()
            if tool_name not in ALLOWED_META_TOOLS:
                raise PlanError(f"'tool' must be one of {sorted(ALLOWED_META_TOOLS)}.")
            args = data.get("arguments")
            if args is None:
                args = {}
            if not isinstance(args, dict):
                raise PlanError("'arguments' must be a JSON object.")
            return Plan(kind, (), message, tool_name=tool_name, tool_args=dict(args), continue_planning=continue_planning)
        items = data.get("statements")
        if not isinstance(items, list) or not items:
            raise PlanError("'statements' must be a non-empty list.")
        limit = 3 if kind is PlanKind.READ else 8
        if len(items) > limit:
            raise PlanError(f"At most {limit} statements for kind '{kind.value}'.")
        statements = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sql"), str):
                raise PlanError("Each statement needs a string 'sql'.")
            params = item.get("params", [])
            if isinstance(params, dict):
                params = dict(params)
            elif isinstance(params, list):
                params = tuple(params)
            else:
                raise PlanError("'params' must be a list or object.")
            statements.append(Statement(item["sql"], params))
        return Plan(kind, tuple(statements), message, continue_planning=continue_planning)
