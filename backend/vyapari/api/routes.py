from __future__ import annotations

import base64
import html
import uuid

from flask import Blueprint, Response, current_app, jsonify, request

from ..agent.models import Mode, Utterance
from ..connectors.base import ConnectorError
from ..container import Container
from ..llm.base import LlmError
from ..speech.base import SpeechError

bp = Blueprint("api", __name__, url_prefix="/api")
MAX_TEXT = 1000


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _c() -> Container:
    return current_app.extensions["container"]


def _mode(value) -> Mode:
    try:
        return Mode(value or "assistant")
    except ValueError as exc:
        raise ApiError(400, "bad_mode", "mode must be 'dictation' or 'assistant'.") from exc


def _input_language(value) -> str | None:
    """None means auto-detect."""
    if not value or value == "auto":
        return None
    if _c().languages.get(value) is None:
        raise ApiError(400, "bad_language", f"Unsupported language: {value}")
    return value


def _reply_language(requested, detected: str | None):
    langs = _c().languages
    if requested and requested != "same":
        if langs.get(requested) is None:
            raise ApiError(400, "bad_language", f"Unsupported language: {requested}")
        return langs.get(requested)
    return langs.resolve(detected)


def _session_id(value) -> str:
    return str(value)[:64] if value else uuid.uuid4().hex


def _user_id(value) -> str:
    cleaned = str(value or "shopkeeper").strip()
    return cleaned[:64] if cleaned else "shopkeeper"


def _require_speech(kind: str):
    engine = _c().stt if kind == "stt" else _c().tts
    if engine is None:
        raise ApiError(503, "speech_unavailable", "Speech service is not configured (set SARVAM_API_KEY).")
    return engine


def _audio_upload():
    file = request.files.get("audio")
    if file is None:
        raise ApiError(400, "no_audio", "Send the recording as multipart field 'audio'.")
    data = file.read()
    if not data:
        raise ApiError(400, "empty_audio", "The recording is empty.")
    return data, file.filename or "speech.webm", file.mimetype or "audio/webm"


@bp.get("/health")
def health():
    c = _c()
    return jsonify(status="ok", speech=c.stt is not None and c.tts is not None)


@bp.get("/languages")
def languages():
    return jsonify([{"code": l.code, "name": l.name, "native_name": l.native_name} for l in _c().languages.all()])


@bp.post("/voice/transcribe")
def transcribe():
    data, name, mime = _audio_upload()
    result = _require_speech("stt").transcribe(data, name, mime, _input_language(request.form.get("language")))
    return jsonify(text=result.text, language=_c().languages.resolve(result.language_code).code)


@bp.post("/voice/speak")
def speak():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    if not text:
        raise ApiError(400, "no_text", "Provide 'text'.")
    language = _reply_language(body.get("language"), None)
    clip = _require_speech("tts").synthesize(text[:MAX_TEXT * 2], language.code)
    return jsonify(audio=base64.b64encode(clip.data).decode(), mime_type=clip.mime_type)


@bp.post("/agent/turn")
def agent_turn():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    if not text:
        raise ApiError(400, "no_text", "Provide 'text'.")
    language = _reply_language(body.get("reply_language"), _input_language(body.get("input_language")))
    utterance = Utterance(
        text[:MAX_TEXT],
        language,
        _mode(body.get("mode")),
        _session_id(body.get("session_id")),
        _user_id(body.get("user_id")),
    )
    return jsonify(_c().agent.handle(utterance).to_dict())


@bp.post("/agent/voice-turn")
def voice_turn():
    data, name, mime = _audio_upload()
    mode = _mode(request.form.get("mode"))
    heard = _require_speech("stt").transcribe(data, name, mime, _input_language(request.form.get("input_language")))
    if not heard.text:
        raise ApiError(422, "nothing_heard", "I could not hear anything. Please try again.")
    language = _reply_language(request.form.get("reply_language"), heard.language_code)
    reply = _c().agent.handle(
        Utterance(
            heard.text[:MAX_TEXT],
            language,
            mode,
            _session_id(request.form.get("session_id")),
            _user_id(request.form.get("user_id")),
        )
    )
    payload = {
        "transcript": heard.text,
        "detected_language": _c().languages.resolve(heard.language_code).code,
        **reply.to_dict(),
        "audio": None,
        "audio_mime": None,
    }
    if mode is Mode.ASSISTANT and _c().tts is not None:
        try:
            clip = _c().tts.synthesize(reply.text, language.code)
            payload["audio"], payload["audio_mime"] = base64.b64encode(clip.data).decode(), clip.mime_type
        except SpeechError:
            pass  # text reply is still delivered
    return jsonify(payload)


# ---- Shopkeeper Dashboard endpoints ---------------------------------------
@bp.get("/dashboard/overview")
def dashboard_overview():
    return jsonify(_c().dashboard.overview())


@bp.get("/dashboard/inventory")
def dashboard_inventory():
    return jsonify(_c().dashboard.inventory())


@bp.get("/dashboard/credits")
def dashboard_credits():
    return jsonify(_c().dashboard.credits())


@bp.get("/dashboard/transactions")
def dashboard_transactions():
    return jsonify(_c().dashboard.transactions())


# ---- Composio-style Connector endpoints -----------------------------------
@bp.get("/connectors")
def connectors_list():
    uid = _user_id(request.args.get("user_id"))
    query = str(request.args.get("q") or "").strip()
    session = _c().connectors.for_user(uid)
    if query:
        return jsonify({"connectors": session.search(query)["connectors"]})
    return jsonify({"connectors": session.list_connectors()})


@bp.post("/connectors/<slug>/connect")
def connector_connect(slug: str):
    body = request.get_json(silent=True) or {}
    uid = _user_id(body.get("user_id") or request.args.get("user_id"))
    redirect_uri = body.get("redirect_uri")
    result = _c().connectors.for_user(uid).connect(slug, redirect_uri=redirect_uri)
    status = 200 if result.get("ok") else 400
    return jsonify(result), status


@bp.post("/connectors/<slug>/disconnect")
def connector_disconnect(slug: str):
    body = request.get_json(silent=True) or {}
    uid = _user_id(body.get("user_id") or request.args.get("user_id"))
    removed = _c().connectors.for_user(uid).disconnect(slug)
    return jsonify({"ok": True, "connector": slug, "disconnected": removed})


@bp.post("/connectors/<slug>/execute")
def connector_execute(slug: str):
    body = request.get_json(silent=True) or {}
    uid = _user_id(body.get("user_id") or request.args.get("user_id"))
    action = str(body.get("action") or "").strip()
    if not action:
        raise ApiError(400, "no_action", "Provide 'action' slug.")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    result = _c().connectors.for_user(uid).execute(slug, action, params)
    status = 200 if result.get("ok") else (401 if result.get("auth_required") else 400)
    return jsonify(result), status


@bp.get("/connectors/oauth/callback")
def connector_oauth_callback():
    error = request.args.get("error")
    if error:
        return _oauth_popup_html(False, "", f"Authorization cancelled: {error}"), 400
    state = request.args.get("state") or ""
    code = request.args.get("code") or ""
    if not state or not code:
        return _oauth_popup_html(False, "", "Missing OAuth state or authorization code."), 400
    try:
        _, slug, creds = _c().connectors.complete_oauth(state, code)
    except ConnectorError as exc:
        return _oauth_popup_html(False, "", str(exc)), 400
    email = creds.account_email or ""
    return _oauth_popup_html(True, slug, f"Connected {slug}" + (f" ({email})" if email else "")), 200


def _oauth_popup_html(ok: bool, connector: str, message: str) -> Response:
    safe_msg = html.escape(message)
    safe_conn = html.escape(connector)
    frontend = html.escape(_c().settings.frontend_url)
    payload = f'{{"type":"vyapari_oauth","ok":{"true" if ok else "false"},"connector":"{safe_conn}","message":"{safe_msg}"}}'
    body = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Vyapari AI Connection</title></head>
<body style="font-family:system-ui,sans-serif;background:#faf8f4;color:#18181b;display:grid;place-items:center;min-height:100vh;margin:0;">
  <div style="background:#fff;border:1px solid #e7e5e4;border-radius:12px;padding:24px 28px;max-width:400px;text-align:center;">
    <h2 style="margin:0 0 8px;font-size:18px;">{"Connection Complete" if ok else "Connection Failed"}</h2>
    <p style="margin:0 0 16px;color:#57534e;font-size:14px;">{safe_msg}</p>
    <a href="{frontend}" style="color:#c2410c;font-size:14px;text-decoration:none;font-weight:600;">Return to Vyapari AI</a>
  </div>
  <script>
    if (window.opener) {{
      window.opener.postMessage({payload}, "*");
      setTimeout(function() {{ window.close(); }}, 900);
    }}
  </script>
</body>
</html>"""
    return Response(body, mimetype="text/html")


@bp.errorhandler(ApiError)
def _api_error(err: ApiError):
    return jsonify(error={"code": err.code, "message": err.message}), err.status


@bp.errorhandler(ConnectorError)
def _connector_error(err: ConnectorError):
    return jsonify(error={"code": "connector_error", "message": str(err)}), 400


@bp.errorhandler(SpeechError)
def _speech_error(err: SpeechError):
    return jsonify(error={"code": "speech_failed", "message": str(err)}), 502


@bp.errorhandler(LlmError)
def _llm_error(err: LlmError):
    return jsonify(error={"code": "llm_failed", "message": str(err)}), 502
