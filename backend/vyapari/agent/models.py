from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..speech.languages import Language
from ..sql.executor import Statement


class Mode(str, Enum):
    DICTATION = "dictation"  # execute quietly, short text confirmation, no speech back
    ASSISTANT = "assistant"  # conversational, spoken reply


class PlanKind(str, Enum):
    READ = "read"
    WRITE = "write"
    TOOL = "tool"
    CHAT = "chat"
    CLARIFY = "clarify"


@dataclass(frozen=True)
class Utterance:
    text: str
    language: Language  # language the reply should be written in
    mode: Mode
    session_id: str
    user_id: str = "shopkeeper"


@dataclass(frozen=True)
class Plan:
    kind: PlanKind
    statements: tuple[Statement, ...] = ()
    message: str = ""
    tool_name: str = ""
    tool_args: dict = field(default_factory=dict)
    continue_planning: bool = False


@dataclass
class AgentReply:
    text: str
    kind: str
    language: str
    mode: str
    artifacts: list[dict] = field(default_factory=list)
    sql: list[str] = field(default_factory=list)
    ok: bool = True

    def to_dict(self) -> dict:
        return {"text": self.text, "kind": self.kind, "language": self.language, "mode": self.mode,
                "artifacts": self.artifacts, "sql": self.sql, "ok": self.ok}
