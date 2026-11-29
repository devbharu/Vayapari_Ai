"""VyapariAgent: facade over plan -> execute -> (repair) -> (multi-step tool loop) -> respond."""
from __future__ import annotations

import json
import re

from ..connectors.base import ConnectorError
from ..connectors.session import ConnectorSessionManager
from ..llm.base import LlmClient
from ..llm.prompts import PromptBuilder
from ..sql.executor import SafeSqlExecutor, SqlExecutionError, SqlRejected
from .artifacts import ArtifactBuilder
from .audit import AuditRepository
from .catalog import CatalogRepository
from .fallbacks import DONE, SORRY
from .memory import SessionMemory
from .models import AgentReply, Mode, Plan, PlanKind, Utterance
from .plan_parser import PlanError, PlanParser, extract_json

PROMPT_ROWS = 25
_MARKDOWN = re.compile(r"[*_`#>]+")


class VyapariAgent:
    def __init__(
        self,
        llm: LlmClient,
        executor: SafeSqlExecutor,
        prompts: PromptBuilder,
        parser: PlanParser,
        catalog: CatalogRepository,
        audit: AuditRepository,
        artifacts: ArtifactBuilder,
        memory: SessionMemory,
        connectors: ConnectorSessionManager | None = None,
        max_repairs: int = 2,
        max_steps: int = 5,
    ):
        self._llm, self._executor, self._prompts, self._parser = llm, executor, prompts, parser
        self._catalog, self._audit, self._artifacts, self._memory = catalog, audit, artifacts, memory
        self._connectors = connectors
        self._max_repairs = max_repairs
        self._max_steps = max_steps

    def handle(self, u: Utterance) -> AgentReply:
        before = self._catalog.snapshot()
        history = self._memory.recent(u.session_id)
        connector_list = self._connectors.for_user(u.user_id).list_connectors() if self._connectors else None

        step_history: list[dict] = []
        collected_reads: list = []
        collected_tools: list[tuple[str, dict]] = []
        executed_sql: list[str] = []
        changes: list[dict] = []
        last_kind = "chat"
        last_outcome: dict = {}

        for step_idx in range(self._max_steps):
            plan, outcome, step_reads, step_changes, tool_result = self._run_step_with_repair(
                u, before, history, connector_list, step_history
            )
            if plan is None:
                text = SORRY.get(u.language.code, SORRY["en-IN"])
                return self._finish(u, "error", text, [], executed_sql, ok=False)

            last_kind = plan.kind.value
            if plan.kind in (PlanKind.CHAT, PlanKind.CLARIFY):
                text = self._clean(plan.message) or SORRY.get(u.language.code, SORRY["en-IN"])
                return self._finish(u, plan.kind.value, text, [], executed_sql)

            last_outcome = outcome
            if step_reads:
                collected_reads.extend(step_reads)
            if step_changes:
                changes.extend(step_changes)
            executed_sql.extend(s.sql for s in plan.statements)

            if plan.kind is PlanKind.TOOL and tool_result is not None:
                collected_tools.append((plan.tool_name, tool_result))
                step_history.append({"step": step_idx + 1, "tool": plan.tool_name, "result": tool_result})
                needs_auth = bool(tool_result.get("auth_required")) or (
                    plan.tool_name == "connector_connect" and not tool_result.get("connected")
                )
                if needs_auth or not plan.continue_planning:
                    break
                continue

            if plan.kind is PlanKind.READ and plan.continue_planning and step_idx < self._max_steps - 1:
                step_history.append({"step": step_idx + 1, "kind": "read", "outcome": outcome})
                continue

            break

        title, view, text = self._respond(u, last_outcome, changes)
        artifacts = self._build_all_artifacts(collected_reads, changes, collected_tools, title, view)
        return self._finish(u, last_kind, text, artifacts, executed_sql)

    # ---- steps ------------------------------------------------------------
    def _run_step_with_repair(
        self,
        u: Utterance,
        before: dict,
        history: list[tuple[str, str]],
        connector_list: list[dict] | None,
        step_history: list[dict],
    ):
        previous_attempt: str | None = None
        for _ in range(self._max_repairs + 1):
            raw = self._llm.complete(
                self._prompts.planner_messages(
                    u.text,
                    u.language,
                    before,
                    history,
                    previous_attempt,
                    connectors=connector_list,
                    step_history=step_history or None,
                ),
                temperature=0.1,
            )
            try:
                plan = self._parser.parse(raw)
            except PlanError as exc:
                previous_attempt = f"{raw[:800]}\nERROR: {exc}"
                continue

            if plan.kind in (PlanKind.CHAT, PlanKind.CLARIFY):
                return plan, {}, [], [], None

            if plan.kind is PlanKind.TOOL:
                try:
                    tool_result = self._execute_tool(u, plan)
                except ConnectorError as exc:
                    previous_attempt = f"{raw[:800]}\nERROR: {exc}"
                    continue
                if not tool_result.get("ok") and not tool_result.get("auth_required") and not (
                    plan.tool_name == "connector_connect" and not tool_result.get("connected")
                ):
                    previous_attempt = f"{raw[:800]}\nERROR: {tool_result.get('error', 'Tool execution failed.')}"
                    continue
                return plan, {"kind": "tool", "tool": plan.tool_name, "result": tool_result}, [], [], tool_result

            try:
                outcome, read_results, changes = self._execute_sql(plan, before)
            except (SqlRejected, SqlExecutionError) as exc:
                self._audit_plan(u, plan, "failed", str(exc))
                previous_attempt = f"{self._describe(plan)}\nERROR: {exc}"
                continue

            self._audit_plan(u, plan, "ok")
            return plan, outcome, read_results, changes, None

        return None, {}, [], [], None

    def _execute_sql(self, plan: Plan, before: dict):
        if plan.kind is PlanKind.READ:
            results = [self._executor.run_read(s) for s in plan.statements]
            outcome = {
                "kind": "read",
                "results": [
                    {
                        "columns": r.columns,
                        "rows": r.rows[:PROMPT_ROWS],
                        "row_count": len(r.rows),
                        "truncated": r.truncated,
                    }
                    for r in results
                ],
            }
            return outcome, results, []
        write = self._executor.run_write_plan(plan.statements)
        changes = CatalogRepository.diff(before, self._catalog.snapshot())
        return {"kind": "write", "statements_applied": len(write.rowcounts)}, [], changes

    def _execute_tool(self, u: Utterance, plan: Plan) -> dict:
        if self._connectors is None:
            raise ConnectorError("External connectors are not enabled.")
        session = self._connectors.for_user(u.user_id)
        args = plan.tool_args or {}
        if plan.tool_name == "connector_search":
            return session.search(str(args.get("query") or ""))
        if plan.tool_name == "connector_connect":
            return session.connect(str(args.get("connector") or ""))
        if plan.tool_name == "connector_execute":
            params = args.get("params") if isinstance(args.get("params"), dict) else {}
            return session.execute(str(args.get("connector") or ""), str(args.get("action") or ""), params)
        raise ConnectorError(f"Unsupported meta-tool '{plan.tool_name}'.")

    def _respond(self, u: Utterance, outcome: dict, changes: list[dict]) -> tuple[str, str, str]:
        done = DONE.get(u.language.code, DONE["en-IN"])
        raw = self._llm.complete(
            self._prompts.responder_messages(u.text, u.language, u.mode.value, outcome, changes),
            temperature=0.3,
        )
        try:
            data = extract_json(raw)
        except PlanError:
            return "", "none", self._clean(raw) or done
        return (
            str(data.get("title") or ""),
            str(data.get("view") or "none"),
            self._clean(str(data.get("reply") or "")) or done,
        )

    def _build_all_artifacts(
        self,
        read_results: list,
        changes: list[dict],
        tool_runs: list[tuple[str, dict]],
        title: str,
        view: str,
    ) -> list[dict]:
        artifacts: list[dict] = []
        if changes:
            item = self._artifacts.from_changes(changes, title)
            if item:
                artifacts.append(item)
        for i, res in enumerate(read_results):
            item = self._artifacts.from_read(res, title if (i == 0 and not tool_runs) else "", view)
            if item:
                artifacts.append(item)
        for i, (tool_name, result) in enumerate(tool_runs):
            item = self._artifacts.from_connector(tool_name, result, title if i == len(tool_runs) - 1 else "")
            if item:
                artifacts.append(item)
        return artifacts

    def _finish(
        self,
        u: Utterance,
        kind: str,
        text: str,
        artifacts: list[dict],
        sql: list[str],
        ok: bool = True,
    ) -> AgentReply:
        self._memory.remember(u.session_id, u.text, text)
        return AgentReply(
            text=text,
            kind=kind,
            language=u.language.code,
            mode=u.mode.value,
            artifacts=artifacts,
            sql=sql,
            ok=ok,
        )

    def _audit_plan(self, u: Utterance, plan: Plan, status: str, error: str | None = None) -> None:
        self._audit.record(
            session_id=u.session_id,
            mode=u.mode.value,
            language=u.language.code,
            transcript=u.text,
            kind=plan.kind.value,
            statements=plan.statements,
            status=status,
            error=error,
        )

    @staticmethod
    def _describe(plan: Plan) -> str:
        return json.dumps(
            [
                {"sql": s.sql, "params": list(s.params) if not isinstance(s.params, dict) else s.params}
                for s in plan.statements
            ],
            ensure_ascii=False,
        )

    @staticmethod
    def _clean(text: str) -> str:
        return _MARKDOWN.sub("", text).strip()
