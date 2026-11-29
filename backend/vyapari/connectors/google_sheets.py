"""Google Sheets connector built from scratch against Google Sheets REST v4."""
from __future__ import annotations

from typing import Any

from .base import ActionDef, ActionParameter, ActionResult, ConnectorExecutionError, Credentials
from .oauth import GoogleOAuthConnector, GoogleOAuthProvider

SHEETS_BASE = "https://sheets.googleapis.com/v4/spreadsheets"


class GoogleSheetsConnector(GoogleOAuthConnector):
    slug = "google_sheets"
    name = "Google Sheets"
    description = "Create spreadsheets and sync sales, expenses, inventory, or customer credit ledgers to Google Sheets."
    category = "spreadsheets"
    scopes = (
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/userinfo.email",
    )

    def __init__(self, oauth: GoogleOAuthProvider):
        super().__init__(oauth)
        self._actions = {
            "create_spreadsheet": ActionDef(
                slug="create_spreadsheet",
                name="Create Spreadsheet",
                description="Create a new Google Sheet, optionally with header columns.",
                parameters=(
                    ActionParameter("title", "string", "Spreadsheet title"),
                    ActionParameter("headers", "array", "Optional list of header column names", required=False, default=[]),
                ),
                handler=self._create_spreadsheet,
            ),
            "append_rows": ActionDef(
                slug="append_rows",
                name="Append Rows",
                description="Append rows of values to an existing Google Sheet.",
                parameters=(
                    ActionParameter("spreadsheet_id", "string", "Google Spreadsheet ID"),
                    ActionParameter("range", "string", "Target A1 range (e.g. Sheet1!A1)", required=False, default="Sheet1!A1"),
                    ActionParameter("rows", "array", "2D array of rows to append"),
                ),
                handler=self._append_rows,
            ),
            "read_range": ActionDef(
                slug="read_range",
                name="Read Range",
                description="Read cell values from an A1 range in a Google Sheet.",
                parameters=(
                    ActionParameter("spreadsheet_id", "string", "Google Spreadsheet ID"),
                    ActionParameter("range", "string", "A1 range to read (e.g. Sheet1!A1:F50)", required=False, default="Sheet1!A1:Z100"),
                ),
                handler=self._read_range,
            ),
            "update_range": ActionDef(
                slug="update_range",
                name="Update Range",
                description="Overwrite cell values in an A1 range in a Google Sheet.",
                parameters=(
                    ActionParameter("spreadsheet_id", "string", "Google Spreadsheet ID"),
                    ActionParameter("range", "string", "Target A1 range (e.g. Sheet1!A1)"),
                    ActionParameter("values", "array", "2D array of values to write"),
                ),
                handler=self._update_range,
            ),
        }

    def actions(self) -> dict[str, ActionDef]:
        return self._actions

    def _create_spreadsheet(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        resp = self._oauth.request_json(
            "POST",
            SHEETS_BASE,
            creds,
            json={"properties": {"title": str(params["title"])}},
        )
        sheet_id = resp.get("spreadsheetId")
        url = resp.get("spreadsheetUrl")
        headers = params.get("headers") or []
        if sheet_id and headers:
            self._oauth.request_json(
                "PUT",
                f"{SHEETS_BASE}/{sheet_id}/values/Sheet1!A1",
                creds,
                params={"valueInputOption": "USER_ENTERED"},
                json={"values": [list(headers)]},
            )
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="create_spreadsheet",
            summary=f"Created Google Sheet '{params['title']}'.",
            data={"spreadsheet_id": sheet_id, "url": url, "title": params["title"]},
        )

    def _append_rows(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        rows = self._require_rows(params.get("rows"), "rows")
        rng = str(params.get("range") or "Sheet1!A1")
        resp = self._oauth.request_json(
            "POST",
            f"{SHEETS_BASE}/{params['spreadsheet_id']}/values/{rng}:append",
            creds,
            params={"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"},
            json={"values": rows},
        )
        updates = resp.get("updates", {})
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="append_rows",
            summary=f"Appended {updates.get('updatedRows', len(rows))} rows to Google Sheet.",
            data={
                "spreadsheet_id": params["spreadsheet_id"],
                "updated_range": updates.get("updatedRange", rng),
                "updated_rows": updates.get("updatedRows", len(rows)),
            },
        )

    def _read_range(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        rng = str(params.get("range") or "Sheet1!A1:Z100")
        resp = self._oauth.request_json("GET", f"{SHEETS_BASE}/{params['spreadsheet_id']}/values/{rng}", creds)
        values = resp.get("values") or []
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="read_range",
            summary=f"Read {len(values)} rows from Google Sheet.",
            data={"spreadsheet_id": params["spreadsheet_id"], "range": resp.get("range", rng), "values": values},
        )

    def _update_range(self, params: dict[str, Any], creds: Credentials) -> ActionResult:
        values = self._require_rows(params.get("values"), "values")
        rng = str(params["range"])
        resp = self._oauth.request_json(
            "PUT",
            f"{SHEETS_BASE}/{params['spreadsheet_id']}/values/{rng}",
            creds,
            params={"valueInputOption": "USER_ENTERED"},
            json={"values": values},
        )
        return ActionResult(
            ok=True,
            connector=self.slug,
            action="update_range",
            summary=f"Updated {resp.get('updatedRows', len(values))} rows in Google Sheet.",
            data={
                "spreadsheet_id": params["spreadsheet_id"],
                "updated_range": resp.get("updatedRange", rng),
                "updated_rows": resp.get("updatedRows", len(values)),
            },
        )

    @staticmethod
    def _require_rows(rows: Any, field: str) -> list[list[Any]]:
        if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
            raise ConnectorExecutionError(f"'{field}' must be a non-empty 2D list of rows.")
        return rows
