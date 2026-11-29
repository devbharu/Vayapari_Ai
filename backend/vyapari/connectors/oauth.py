"""Shared Google OAuth 2.0 client for Google connectors (Gmail, Google Sheets)."""
from __future__ import annotations

import time
from urllib.parse import urlencode

import requests

from ..config import Settings
from .base import BaseConnector, ConnectorAuthRequired, ConnectorConfigError, ConnectorExecutionError, Credentials

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleOAuthProvider:
    """Handles Google OAuth 2.0 URL building, code exchange, token refresh, and HTTP calls."""

    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self._s = settings
        self._http = session or requests.Session()

    def is_configured(self) -> bool:
        return bool(self._s.google_client_id and self._s.google_client_secret)

    def build_auth_url(self, scopes: tuple[str, ...], state: str, redirect_uri: str) -> str:
        self._require_config()
        params = {
            "client_id": self._s.google_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    def exchange_code(self, code: str, redirect_uri: str, default_scopes: tuple[str, ...]) -> Credentials:
        self._require_config()
        data = {
            "code": code,
            "client_id": self._s.google_client_id,
            "client_secret": self._s.google_client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        payload = self._post_token(data)
        creds = self._to_credentials(payload, fallback_scopes=default_scopes)
        creds.account_email = self._fetch_email(creds.access_token)
        return creds

    def refresh_credentials(self, creds: Credentials) -> Credentials:
        self._require_config()
        if not creds.refresh_token:
            raise ConnectorAuthRequired("No refresh token available. Please reconnect your Google account.")
        data = {
            "refresh_token": creds.refresh_token,
            "client_id": self._s.google_client_id,
            "client_secret": self._s.google_client_secret,
            "grant_type": "refresh_token",
        }
        payload = self._post_token(data)
        refreshed = self._to_credentials(payload, fallback_scopes=creds.scopes)
        if not refreshed.refresh_token:
            refreshed.refresh_token = creds.refresh_token
        refreshed.account_email = creds.account_email or self._fetch_email(refreshed.access_token)
        return refreshed

    def request_json(self, method: str, url: str, creds: Credentials, **kwargs) -> dict:
        headers = dict(kwargs.pop("headers", {}) or {})
        headers["Authorization"] = f"{creds.token_type} {creds.access_token}"
        try:
            resp = self._http.request(method, url, headers=headers, timeout=20, **kwargs)
        except requests.RequestException as exc:
            raise ConnectorExecutionError(f"Could not reach Google API: {exc}") from exc
        if resp.status_code == 401:
            raise ConnectorAuthRequired("Google access token expired or was revoked.")
        if resp.status_code >= 400:
            raise ConnectorExecutionError(f"Google API returned {resp.status_code}: {resp.text[:250]}")
        return resp.json() if resp.content else {}

    def _require_config(self) -> None:
        if not self.is_configured():
            raise ConnectorConfigError(
                "Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env."
            )

    def _post_token(self, data: dict[str, str]) -> dict:
        try:
            resp = self._http.post(GOOGLE_TOKEN_URL, data=data, timeout=20)
        except requests.RequestException as exc:
            raise ConnectorExecutionError(f"Google OAuth request failed: {exc}") from exc
        if resp.status_code != 200:
            raise ConnectorExecutionError(f"Google OAuth returned {resp.status_code}: {resp.text[:250]}")
        return resp.json()

    def _fetch_email(self, access_token: str) -> str | None:
        try:
            resp = self._http.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            if resp.status_code == 200:
                return resp.json().get("email")
        except requests.RequestException:
            pass
        return None

    @staticmethod
    def _to_credentials(payload: dict, fallback_scopes: tuple[str, ...]) -> Credentials:
        expires_in = payload.get("expires_in")
        expires_at = (time.time() + float(expires_in)) if expires_in else None
        scope_str = str(payload.get("scope") or "").strip()
        scopes = tuple(scope_str.split()) if scope_str else fallback_scopes
        return Credentials(
            access_token=str(payload.get("access_token") or ""),
            refresh_token=payload.get("refresh_token"),
            expires_at=expires_at,
            token_type=str(payload.get("token_type") or "Bearer"),
            scopes=scopes,
        )


class GoogleOAuthConnector(BaseConnector):
    """Shared base for Google OAuth2 connectors so Gmail & Sheets avoid duplicating auth flows."""

    def __init__(self, oauth: GoogleOAuthProvider):
        self._oauth = oauth

    def is_configured(self) -> bool:
        return self._oauth.is_configured()

    def build_auth_url(self, state: str, redirect_uri: str) -> str:
        return self._oauth.build_auth_url(self.scopes, state, redirect_uri)

    def exchange_code(self, code: str, redirect_uri: str) -> Credentials:
        return self._oauth.exchange_code(code, redirect_uri, self.scopes)

    def refresh_credentials(self, creds: Credentials) -> Credentials:
        return self._oauth.refresh_credentials(creds)
