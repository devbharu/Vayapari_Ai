"""Per-user connector sessions exposing Composio-style meta-tools: search, connect, execute."""
from __future__ import annotations

import time
from typing import Any

from .base import BaseConnector, ConnectorAuthRequired, ConnectorConfigError, ConnectorError, Credentials
from .registry import ConnectorRegistry
from .store import CredentialStore

REFRESH_SKEW_SECONDS = 60


class ConnectorSession:
    """Bound to a single shopkeeper/user; provides search, connect, and execute meta-tools."""

    def __init__(self, user_id: str, registry: ConnectorRegistry, store: CredentialStore, default_redirect_uri: str):
        self._user_id = user_id or "shopkeeper"
        self._registry = registry
        self._store = store
        self._redirect_uri = default_redirect_uri

    @property
    def user_id(self) -> str:
        return self._user_id

    def list_connectors(self) -> list[dict[str, Any]]:
        connections = self._store.list_connections(self._user_id)
        items = []
        for connector in self._registry.all():
            info = connector.describe()
            conn_state = connections.get(connector.slug) or {}
            info["connected"] = bool(conn_state.get("connected", False))
            info["account_email"] = conn_state.get("account_email")
            info["updated_at"] = conn_state.get("updated_at")
            items.append(info)
        return items

    # ---- Meta-tool 1: search -----------------------------------------------
    def search(self, query: str = "") -> dict[str, Any]:
        matches = self._registry.search(query)
        connections = self._store.list_connections(self._user_id)
        for item in matches:
            conn_state = connections.get(item["slug"]) or {}
            item["connected"] = bool(conn_state.get("connected", False))
            item["account_email"] = conn_state.get("account_email")
        return {"ok": True, "tool": "connector_search", "query": query, "connectors": matches}

    # ---- Meta-tool 2: connect ----------------------------------------------
    def connect(self, connector_slug: str, redirect_uri: str | None = None) -> dict[str, Any]:
        connector = self._require_connector(connector_slug)
        existing = self._store.get_credentials(self._user_id, connector.slug)
        if existing is not None:
            return {
                "ok": True,
                "tool": "connector_connect",
                "connector": connector.slug,
                "name": connector.name,
                "connected": True,
                "account_email": existing.account_email,
                "auth_url": None,
                "message": f"{connector.name} is already connected.",
            }
        target_redirect = redirect_uri or self._redirect_uri
        state = self._store.create_oauth_state(self._user_id, connector.slug, target_redirect)
        try:
            auth_url = connector.build_auth_url(state, target_redirect)
        except ConnectorConfigError as exc:
            return {
                "ok": False,
                "tool": "connector_connect",
                "connector": connector.slug,
                "name": connector.name,
                "connected": False,
                "configured": False,
                "auth_url": None,
                "error": str(exc),
            }
        return {
            "ok": True,
            "tool": "connector_connect",
            "connector": connector.slug,
            "name": connector.name,
            "connected": False,
            "configured": True,
            "state": state,
            "auth_url": auth_url,
            "message": f"Authorize {connector.name} using the connect link.",
        }

    # ---- Meta-tool 3: execute ----------------------------------------------
    def execute(self, connector_slug: str, action_slug: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        connector = self._require_connector(connector_slug)
        creds = self._store.get_credentials(self._user_id, connector.slug)
        if creds is None:
            connect_info = self.connect(connector.slug)
            self._store.record_audit(self._user_id, connector.slug, action_slug, "auth_required", "Not connected")
            return {
                "ok": False,
                "tool": "connector_execute",
                "connector": connector.slug,
                "name": connector.name,
                "action": action_slug,
                "auth_required": True,
                "auth_url": connect_info.get("auth_url"),
                "configured": connect_info.get("configured", connector.is_configured()),
                "error": connect_info.get("error") or f"{connector.name} is not connected yet.",
            }
        try:
            creds = self._ensure_fresh(connector, creds)
            result = connector.execute(action_slug, params or {}, creds)
            self._store.record_audit(self._user_id, connector.slug, action_slug, "ok")
            return {"tool": "connector_execute", **result.to_dict()}
        except ConnectorAuthRequired as exc:
            self._store.delete_credentials(self._user_id, connector.slug)
            connect_info = self.connect(connector.slug)
            self._store.record_audit(self._user_id, connector.slug, action_slug, "auth_required", str(exc))
            return {
                "ok": False,
                "tool": "connector_execute",
                "connector": connector.slug,
                "name": connector.name,
                "action": action_slug,
                "auth_required": True,
                "auth_url": connect_info.get("auth_url"),
                "configured": connect_info.get("configured", connector.is_configured()),
                "error": str(exc),
            }
        except ConnectorError as exc:
            self._store.record_audit(self._user_id, connector.slug, action_slug, "failed", str(exc))
            return {
                "ok": False,
                "tool": "connector_execute",
                "connector": connector.slug,
                "name": connector.name,
                "action": action_slug,
                "error": str(exc),
            }

    def disconnect(self, connector_slug: str) -> bool:
        self._require_connector(connector_slug)
        return self._store.delete_credentials(self._user_id, connector_slug)

    def _ensure_fresh(self, connector: BaseConnector, creds: Credentials) -> Credentials:
        if creds.expires_at is None or creds.expires_at > time.time() + REFRESH_SKEW_SECONDS:
            return creds
        refreshed = connector.refresh_credentials(creds)
        self._store.save_credentials(self._user_id, connector.slug, refreshed)
        return refreshed

    def _require_connector(self, slug: str) -> BaseConnector:
        connector = self._registry.get((slug or "").strip().lower())
        if connector is None:
            raise ConnectorError(f"Unknown connector '{slug}'.")
        return connector


class ConnectorSessionManager:
    """Factory for per-user ConnectorSession instances and OAuth callback completion."""

    def __init__(self, registry: ConnectorRegistry, store: CredentialStore, default_redirect_uri: str):
        self._registry = registry
        self._store = store
        self._redirect_uri = default_redirect_uri

    @property
    def registry(self) -> ConnectorRegistry:
        return self._registry

    def for_user(self, user_id: str) -> ConnectorSession:
        return ConnectorSession(user_id or "shopkeeper", self._registry, self._store, self._redirect_uri)

    def complete_oauth(self, state: str, code: str) -> tuple[str, str, Credentials]:
        found = self._store.consume_oauth_state(state)
        if found is None:
            raise ConnectorError("Invalid or expired OAuth state.")
        user_id, connector_slug, redirect_uri = found
        connector = self._registry.get(connector_slug)
        if connector is None:
            raise ConnectorError(f"Unknown connector '{connector_slug}'.")
        creds = connector.exchange_code(code, redirect_uri)
        self._store.save_credentials(user_id, connector_slug, creds)
        return user_id, connector_slug, creds
