import json
import time

from cryptography.fernet import Fernet

from vyapari.agent.agent import VyapariAgent
from vyapari.agent.artifacts import ArtifactBuilder
from vyapari.agent.audit import AuditRepository
from vyapari.agent.catalog import CatalogRepository
from vyapari.agent.memory import SessionMemory
from vyapari.agent.models import Mode, Utterance
from vyapari.agent.plan_parser import PlanParser
from vyapari.config import Settings
from vyapari.connectors import (
    ConnectorRegistry,
    ConnectorSessionManager,
    CredentialStore,
    Credentials,
    GmailConnector,
    GoogleOAuthProvider,
    GoogleSheetsConnector,
    TokenCipher,
)
from vyapari.llm.prompts import PromptBuilder
from vyapari.speech.languages import LanguageRegistry
from vyapari.sql.executor import SafeSqlExecutor, SqlExecutionError, SqlRejected, Statement

from .fakes import ScriptedLlm, j


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.content = json.dumps(self._payload).encode("utf-8") if payload is not None else b""
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


class FakeHttpSession:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.handler(method, url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)


def _settings(tmp_path):
    return Settings(
        db_path=tmp_path / "c.db",
        omniroute_base_url="http://x/v1",
        omniroute_api_key="k",
        omniroute_model="auto",
        sarvam_api_key="k",
        sarvam_base_url="http://s",
        stt_model="saaras:v3",
        tts_model="bulbul:v3",
        tts_speaker="shubh",
        default_language="hi-IN",
        sql_max_rows=200,
        sql_timeout_ms=2000,
        llm_timeout_s=5,
        cors_origins=("http://localhost:5173",),
        connector_encryption_key=Fernet.generate_key().decode("ascii"),
        google_client_id="gid-123",
        google_client_secret="gsec-456",
        google_redirect_uri="http://localhost:5000/api/connectors/oauth/callback",
    )


def _build_connectors(db, tmp_path, http_handler):
    cfg = _settings(tmp_path)
    http = FakeHttpSession(http_handler)
    oauth = GoogleOAuthProvider(cfg, session=http)
    registry = ConnectorRegistry()
    registry.register(GmailConnector(oauth))
    registry.register(GoogleSheetsConnector(oauth))
    cipher = TokenCipher(cfg.connector_encryption_key)
    store = CredentialStore(db, cipher)
    manager = ConnectorSessionManager(registry, store, cfg.google_redirect_uri)
    return manager, store, http


def test_connector_tables_blocked_from_llm_sql(db):
    executor = SafeSqlExecutor(db)
    for tbl in ("connector_connections", "oauth_states", "connector_audit"):
        try:
            executor.run_read(Statement(f"SELECT * FROM {tbl}"))
            assert False, f"Expected denial for {tbl}"
        except (SqlRejected, SqlExecutionError):
            pass


def test_encrypted_credential_store_and_oauth_state(db, tmp_path):
    manager, store, _ = _build_connectors(db, tmp_path, lambda *a, **kw: FakeResponse(200, {}))
    creds = Credentials(access_token="ya29.secret", refresh_token="1//refresh", expires_at=time.time() + 3600,
                        scopes=("scope1",), account_email="anna@kirana.in")
    store.save_credentials("shop1", "gmail", creds)

    # Raw DB value must not contain plaintext token
    conn = db.connect_trusted()
    raw_row = conn.execute("SELECT encrypted_tokens FROM connector_connections WHERE user_id='shop1'").fetchone()
    conn.close()
    assert "ya29.secret" not in raw_row["encrypted_tokens"]

    loaded = store.get_credentials("shop1", "gmail")
    assert loaded is not None and loaded.access_token == "ya29.secret" and loaded.account_email == "anna@kirana.in"

    state = store.create_oauth_state("shop1", "google_sheets", "http://localhost/cb")
    assert store.consume_oauth_state(state) == ("shop1", "google_sheets", "http://localhost/cb")
    assert store.consume_oauth_state(state) is None  # one-time consumption


def test_session_meta_tools_search_connect_and_execute_with_refresh(db, tmp_path):
    def handler(method, url, **kwargs):
        if "oauth2.googleapis.com/token" in url:
            return FakeResponse(200, {"access_token": "ya29.fresh", "expires_in": 3600, "token_type": "Bearer"})
        if "messages/send" in url:
            return FakeResponse(200, {"id": "msg-99", "threadId": "thr-1"})
        if "sheets.googleapis.com/v4/spreadsheets" in url and method == "POST":
            return FakeResponse(200, {"spreadsheetId": "sheet-1", "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/sheet-1"})
        if "/values/Sheet1!A1" in url and method == "PUT":
            return FakeResponse(200, {"updatedRows": 1})
        return FakeResponse(200, {})

    manager, store, http = _build_connectors(db, tmp_path, handler)
    session = manager.for_user("anna")

    found = session.search("spreadsheet")
    assert found["connectors"][0]["slug"] == "google_sheets"
    assert found["connectors"][0]["connected"] is False

    # Executing before connect returns auth_required + auth_url
    blocked = session.execute("gmail", "send_email", {"to": "s@x.com", "subject": "Order", "body": "10 kg rice"})
    assert not blocked["ok"] and blocked["auth_required"] and "accounts.google.com" in blocked["auth_url"]

    # Save expired token -> execute auto-refreshes and succeeds
    store.save_credentials("anna", "gmail", Credentials(
        access_token="ya29.stale", refresh_token="1//ref", expires_at=time.time() - 10, account_email="anna@shop.in"
    ))
    sent = session.execute("gmail", "send_email", {"to": "supplier@dal.in", "subject": "Restock", "body": "Send 20kg dal"})
    assert sent["ok"] and sent["data"]["id"] == "msg-99"
    assert store.get_credentials("anna", "gmail").access_token == "ya29.fresh"

    store.save_credentials("anna", "google_sheets", Credentials(
        access_token="ya29.sheets", refresh_token="1//s", expires_at=time.time() + 3600
    ))
    created = session.execute("google_sheets", "create_spreadsheet", {"title": "Kirana Khata", "headers": ["Item", "Stock"]})
    assert created["ok"] and created["data"]["spreadsheet_id"] == "sheet-1"


def test_agent_multistep_db_read_then_connector_execute(db, tmp_path):
    def handler(method, url, **kwargs):
        if "messages/send" in url:
            return FakeResponse(200, {"id": "msg-555", "threadId": "thr-555"})
        return FakeResponse(200, {})

    manager, store, http = _build_connectors(db, tmp_path, handler)
    store.save_credentials("shopkeeper", "gmail", Credentials(
        access_token="ya29.live", refresh_token="1//r", expires_at=time.time() + 3600, account_email="anna@shop.in"
    ))

    step1 = j(kind="read", next="continue", statements=[{"sql": "SELECT name, stock_qty FROM products WHERE name = ?", "params": ["Rice"]}])
    step2 = j(kind="tool", tool="connector_execute", arguments={
        "connector": "gmail",
        "action": "send_email",
        "params": {"to": "supplier@rice.in", "subject": "Rice stock", "body": "Rice stock is 100 kg"},
    })
    final = j(reply="I checked rice stock and emailed your supplier.", title="Supplier emailed", view="none")

    llm = ScriptedLlm(step1, step2, final)
    agent = VyapariAgent(
        llm, SafeSqlExecutor(db), PromptBuilder(), PlanParser(),
        CatalogRepository(db), AuditRepository(db), ArtifactBuilder(), SessionMemory(),
        connectors=manager,
    )
    reply = agent.handle(Utterance("email rice stock to supplier@rice.in", LanguageRegistry().get("en-IN"), Mode.ASSISTANT, "s1"))
    assert reply.ok and reply.kind == "tool"
    assert any(a["type"] == "connector_result" for a in reply.artifacts)
    assert "<step_history>" in llm.calls[1][1]["content"]
