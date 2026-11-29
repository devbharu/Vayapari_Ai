"""Connector framework ports and domain models (Composio-style, built from scratch)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Callable


class ConnectorError(Exception):
    """Base error for connector operations."""


class ConnectorConfigError(ConnectorError):
    """OAuth client credentials or connector settings are missing."""


class ConnectorAuthRequired(ConnectorError):
    """The user has not connected this integration or needs to re-authenticate."""


class ConnectorExecutionError(ConnectorError):
    """External API call failed or parameters were invalid."""


@dataclass(frozen=True)
class ActionParameter:
    name: str
    type: str
    description: str
    required: bool = True
    default: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "description": self.description,
            "required": self.required,
            **({"default": self.default} if self.default is not None else {}),
        }


@dataclass(frozen=True)
class ActionDef:
    slug: str
    name: str
    description: str
    parameters: tuple[ActionParameter, ...]
    handler: Callable[[dict[str, Any], "Credentials"], "ActionResult"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "parameters": [p.to_dict() for p in self.parameters],
        }


@dataclass
class Credentials:
    access_token: str
    refresh_token: str | None = None
    expires_at: float | None = None
    token_type: str = "Bearer"
    scopes: tuple[str, ...] = ()
    account_email: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Credentials":
        return cls(
            access_token=str(data.get("access_token") or ""),
            refresh_token=data.get("refresh_token"),
            expires_at=data.get("expires_at"),
            token_type=str(data.get("token_type") or "Bearer"),
            scopes=tuple(data.get("scopes") or ()),
            account_email=data.get("account_email"),
        )


@dataclass
class ActionResult:
    ok: bool
    connector: str
    action: str
    summary: str
    data: Any = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "connector": self.connector,
            "action": self.action,
            "summary": self.summary,
            "data": self.data,
            "error": self.error,
        }


class BaseConnector(ABC):
    """Abstract connector implemented by external integrations (Gmail, Google Sheets, ...)."""

    slug: str
    name: str
    description: str
    category: str = "productivity"
    auth_type: str = "oauth2"
    scopes: tuple[str, ...] = ()

    @abstractmethod
    def actions(self) -> dict[str, ActionDef]:
        """Return map of action_slug -> ActionDef."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Whether OAuth/API client configuration is present."""

    @abstractmethod
    def build_auth_url(self, state: str, redirect_uri: str) -> str:
        """Return external OAuth authorization URL for the user."""

    @abstractmethod
    def exchange_code(self, code: str, redirect_uri: str) -> Credentials:
        """Exchange an OAuth authorization code for credentials."""

    @abstractmethod
    def refresh_credentials(self, creds: Credentials) -> Credentials:
        """Refresh expired OAuth credentials."""

    def execute(self, action_slug: str, params: dict[str, Any], creds: Credentials) -> ActionResult:
        action = self.actions().get(action_slug)
        if action is None:
            raise ConnectorExecutionError(f"Unknown action '{action_slug}' for connector '{self.slug}'.")
        validated = self._validate_params(action, params or {})
        return action.handler(validated, creds)

    def describe(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "auth_type": self.auth_type,
            "scopes": list(self.scopes),
            "configured": self.is_configured(),
            "actions": [a.to_dict() for a in self.actions().values()],
        }

    @staticmethod
    def _validate_params(action: ActionDef, raw: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ConnectorExecutionError("Action parameters must be a JSON object.")
        resolved: dict[str, Any] = {}
        for param in action.parameters:
            if param.name in raw and raw[param.name] is not None:
                resolved[param.name] = raw[param.name]
            elif param.default is not None:
                resolved[param.name] = param.default
            elif param.required:
                raise ConnectorExecutionError(f"Missing required parameter '{param.name}' for {action.slug}.")
        return resolved
