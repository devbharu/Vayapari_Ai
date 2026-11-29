"""Encrypted SQLite store for per-user connector credentials, OAuth states, and audit logs."""
from __future__ import annotations

import secrets
import time
from typing import Any

from ..db.database import Database
from .base import Credentials
from .crypto import TokenCipher


class CredentialStore:
    """Trusted storage layer for connector OAuth credentials."""

    def __init__(self, database: Database, cipher: TokenCipher):
        self._db = database
        self._cipher = cipher

    def save_credentials(self, user_id: str, connector_slug: str, creds: Credentials) -> None:
        encrypted = self._cipher.encrypt_json(creds.to_dict())
        scopes = " ".join(creds.scopes)
        conn = self._db.connect_trusted()
        try:
            conn.execute(
                """
                INSERT INTO connector_connections(user_id, connector_slug, status, account_email, scopes, encrypted_tokens, updated_at)
                VALUES (?, ?, 'connected', ?, ?, ?, datetime('now','localtime'))
                ON CONFLICT(user_id, connector_slug) DO UPDATE SET
                    status = 'connected',
                    account_email = COALESCE(excluded.account_email, connector_connections.account_email),
                    scopes = excluded.scopes,
                    encrypted_tokens = excluded.encrypted_tokens,
                    updated_at = datetime('now','localtime')
                """,
                (user_id, connector_slug, creds.account_email, scopes, encrypted),
            )
            conn.commit()
        finally:
            conn.close()

    def get_credentials(self, user_id: str, connector_slug: str) -> Credentials | None:
        conn = self._db.connect_trusted()
        try:
            row = conn.execute(
                "SELECT encrypted_tokens, status FROM connector_connections WHERE user_id = ? AND connector_slug = ?",
                (user_id, connector_slug),
            ).fetchone()
        finally:
            conn.close()
        if row is None or row["status"] != "connected":
            return None
        try:
            data = self._cipher.decrypt_json(row["encrypted_tokens"])
        except ValueError:
            return None
        return Credentials.from_dict(data)

    def delete_credentials(self, user_id: str, connector_slug: str) -> bool:
        conn = self._db.connect_trusted()
        try:
            cur = conn.execute(
                "DELETE FROM connector_connections WHERE user_id = ? AND connector_slug = ?",
                (user_id, connector_slug),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_connections(self, user_id: str) -> dict[str, dict[str, Any]]:
        conn = self._db.connect_trusted()
        try:
            rows = conn.execute(
                "SELECT connector_slug, status, account_email, scopes, updated_at "
                "FROM connector_connections WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        finally:
            conn.close()
        return {
            r["connector_slug"]: {
                "connected": r["status"] == "connected",
                "status": r["status"],
                "account_email": r["account_email"],
                "scopes": r["scopes"].split() if r["scopes"] else [],
                "updated_at": r["updated_at"],
            }
            for r in rows
        }

    def create_oauth_state(self, user_id: str, connector_slug: str, redirect_uri: str, ttl_seconds: int = 600) -> str:
        state = secrets.token_urlsafe(24)
        expires_at = int(time.time()) + ttl_seconds
        conn = self._db.connect_trusted()
        try:
            conn.execute("DELETE FROM oauth_states WHERE expires_at < ?", (int(time.time()),))
            conn.execute(
                "INSERT INTO oauth_states(state, user_id, connector_slug, redirect_uri, expires_at) VALUES (?,?,?,?,?)",
                (state, user_id, connector_slug, redirect_uri, expires_at),
            )
            conn.commit()
        finally:
            conn.close()
        return state

    def consume_oauth_state(self, state: str) -> tuple[str, str, str] | None:
        if not state:
            return None
        now = int(time.time())
        conn = self._db.connect_trusted()
        try:
            row = conn.execute(
                "SELECT user_id, connector_slug, redirect_uri, expires_at FROM oauth_states WHERE state = ?",
                (state,),
            ).fetchone()
            conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
            conn.commit()
        finally:
            conn.close()
        if row is None or int(row["expires_at"]) < now:
            return None
        return row["user_id"], row["connector_slug"], row["redirect_uri"]

    def record_audit(self, user_id: str, connector_slug: str, action_slug: str, status: str,
                     error: str | None = None) -> None:
        conn = self._db.connect_trusted()
        try:
            conn.execute(
                "INSERT INTO connector_audit(user_id, connector_slug, action_slug, status, error) VALUES (?,?,?,?,?)",
                (user_id, connector_slug, action_slug, status, error),
            )
            conn.commit()
        finally:
            conn.close()
