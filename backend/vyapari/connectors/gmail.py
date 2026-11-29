"""Gmail connector built from scratch against Gmail REST v1."""
from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

from .base import ActionDef, ActionParameter, ActionResult, Credentials
from .oauth import GoogleOAuthConnector, GoogleOAuthProvider

GMAIL_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


class GmailConnector(GoogleOAuthConnector):
    slug = "gmail"
    name = "Gmail"
    description = "Send supplier orders, customer payment reminders, and daily shop summaries via Gmail, or read incoming emails."
    category = "communication"
    scopes = (
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.compose",
        "https://www.googleapis.com/auth/userinfo.email",
    )

    def __init__(self, oauth: GoogleOAuthProvider):
        super().__init__(oauth)
        self._actions = {
            "send_email": ActionDef(
                slug="send_email",
                name="Send Email",
                description="Send an email to a supplier, customer, or accountant.",
                parameters=(
                    ActionParameter("to", "string", "Recipient email address"),
                    ActionParameter("subject", "string", "Email subject line"),
                    ActionParameter("body", "string", "Plain text body of the email"),
                ),
                handler=self._send_email,
            ),
            "create_draft": ActionDef(
                slug="create_draft",
                name="Create Draft",
                description="Save an email draft in Gmail for review before sending.",
                parameters=(
                    ActionParameter("to", "string", "Recipient email address"),
                    ActionParameter("subject", "string", "Email subject line"),
                    ActionParameter("body", "string", "Plain text body of the draft"),
                ),
                handler=self._create_draft,
            ),
            "list_messages": ActionDef(
                slug="list_messages",
                name="List Messages",
                description="Search or list recent emails in the inbox.",
                parameters=(
                    ActionParameter("query", "string", "Gmail search query (e.g. from:supplier)", required=False, default=""),
                    ActionParameter("max_results", "integer", "Maximum emails to return (1-20)", required=False, default=10),
                ),
                handler=self._list_messages,
            ),
            "read_message": ActionDef(
                slug="read_message",
                name="Read Message",
                description="Read a specific email by its Gmail message id.",
                parameters=(
                    ActionParameter("message_id", "string", "Gmail message id"),
                ),
                handler=self._read_message,
            ),
        }

    def actions(self) -> dict[str, ActionDef]:
        return self._actions

    def _send_email(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        raw = self._encode_mime(params["to"], params["subject"], params["body"])
        resp = self._oauth.request_json("POST", f"{GMAIL_BASE}/messages/send", creds, json={"raw": raw})
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="send_email",
            summary=f"Email sent to {params['to']} with subject '{params['subject']}'.",
            data={"id": resp.get("id"), "threadId": resp.get("threadId"), "to": params["to"], "subject": params["subject"]},
        )

    def _create_draft(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        raw = self._encode_mime(params["to"], params["subject"], params["body"])
        resp = self._oauth.request_json("POST", f"{GMAIL_BASE}/drafts", creds, json={"message": {"raw": raw}})
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="create_draft",
            summary=f"Draft created for {params['to']} with subject '{params['subject']}'.",
            data={"id": resp.get("id"), "to": params["to"], "subject": params["subject"]},
        )

    def _list_messages(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        limit = max(1, min(int(params.get("max_results") or 10), 20))
        query = str(params.get("query") or "")
        listing = self._oauth.request_json(
            "GET", f"{GMAIL_BASE}/messages", creds, params={"q": query, "maxResults": limit}
        )
        items = []
        for entry in listing.get("messages") or []:
            msg_id = entry.get("id")
            if not msg_id:
                continue
            detail = self._oauth.request_json(
                "GET",
                f"{GMAIL_BASE}/messages/{msg_id}",
                creds,
                params=[("format", "metadata"), ("metadataHeaders", "From"), ("metadataHeaders", "Subject"), ("metadataHeaders", "Date")],
            )
            headers = {h["name"].lower(): h["value"] for h in detail.get("payload", {}).get("headers", []) if "name" in h}
            items.append({
                "id": msg_id,
                "from": headers.get("from", ""),
                "subject": headers.get("subject", "(no subject)"),
                "date": headers.get("date", ""),
                "snippet": detail.get("snippet", ""),
            })
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="list_messages",
            summary=f"Found {len(items)} Gmail messages.",
            data={"messages": items},
        )

    def _read_message(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        detail = self._oauth.request_json("GET", f"{GMAIL_BASE}/messages/{params['message_id']}", creds, params={"format": "full"})
        payload = detail.get("payload", {})
        headers = {h["name"].lower(): h["value"] for h in payload.get("headers", []) if "name" in h}
        body = self._extract_body(payload) or detail.get("snippet", "")
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="read_message",
            summary=f"Read email '{headers.get('subject', '(no subject)')}'.",
            data={
                "id": detail.get("id"),
                "from": headers.get("from", ""),
                "to": headers.get("to", ""),
                "subject": headers.get("subject", ""),
                "date": headers.get("date", ""),
                "body": body[:4000],
            },
        )

    @staticmethod
    def _encode_mime(to: str, subject: str, body: str) -> str:
        msg = EmailMessage()
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    @classmethod
    def _extract_body(cls, payload: dict[str, Any]) -> str:
        data = payload.get("body", {}).get("data")
        if data and payload.get("mimeType", "").startswith("text/plain"):
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        for part in payload.get("parts") or []:
            found = cls._extract_body(part)
            if found:
                return found
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        return ""
