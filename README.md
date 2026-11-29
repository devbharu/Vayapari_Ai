# Vyapari AI

Voice-first, multilingual business assistant for kirana shopkeepers.
Speak a sale, an expense, a payment, a stock query, or an external sync; the assistant executes it and answers in your chosen language.

## Status

| Phase | Scope | State |
|-------|-------|-------|
| 1 | Backend core: SQLite, LLM-written SQL with safety layer, Sarvam STT/TTS, OmniRoute LLM, agent, REST API | Done |
| 2 | Connector framework (Composio-style, built from scratch): BaseConnector, Registry, Encrypted CredentialStore, Google OAuth2, Gmail, Google Sheets, and 3 LLM meta-tools (`connector_search`, `connector_connect`, `connector_execute`) | Done |
| 3 | React frontend (Context API): Kirana sidebar dashboard, voice-only chat desk (Dictation + AI modes, dual language selectors), Claude-style artifacts panel, Connected Apps view | Done |

## Project Structure

```
backend/
  app.py
  seed_demo.py
  requirements.txt
  vyapari/
    config.py                 # Environment settings
    container.py              # Composition root
    db/
      schema.sql              # Business tables, triggers, trusted audit & connector tables
      database.py             # Trusted, read-only, and authorizer-guarded SQLite handles
      dashboard.py            # Trusted dashboard queries (overview, inventory, credits, ledger)
      seed.py                 # Demo products & customers with multilingual aliases
    sql/
      policy.py               # ReadPolicy & WritePolicy SQLite authorizers
      executor.py             # Layered safe SQL executor
    connectors/
      base.py                 # BaseConnector, ActionDef, ActionParameter, Credentials, ActionResult
      crypto.py               # Fernet encryption for stored OAuth tokens
      store.py                # Per-user encrypted credential store, OAuth CSRF states, audit log
      oauth.py                # Google OAuth2 provider & shared GoogleOAuthConnector base
      gmail.py                # Gmail REST v1 connector (send_email, create_draft, list_messages, read_message)
      google_sheets.py        # Google Sheets REST v4 connector (create_spreadsheet, append_rows, read_range, update_range)
      registry.py             # ConnectorRegistry & keyword action search
      session.py              # ConnectorSession & ConnectorSessionManager (search, connect, execute meta-tools)
    llm/
      base.py                 # LlmClient port
      omniroute.py            # OmniRoute OpenAI-compatible gateway adapter (localhost:20128)
      prompts.py              # Fenced, injection-resistant planner & responder prompts
    speech/
      base.py                 # SpeechToText & TextToSpeech ports
      languages.py            # 11 Indian languages supported end-to-end
      sarvam.py               # Sarvam STT (saaras:v3) & TTS (bulbul:v3)
    agent/
      agent.py                # VyapariAgent multi-step plan -> execute -> repair -> tool -> respond facade
      models.py               # Utterance, Plan, PlanKind, Mode, AgentReply
      plan_parser.py          # Strict JSON plan & tool parser
      artifacts.py            # Trusted UI artifact builder (metric, table, bar, changes, connector cards)
      catalog.py              # Compact shop snapshot & post-write diff
      audit.py                # Trusted SQL audit logger
      memory.py               # Bounded per-session conversation memory
      fallbacks.py            # Localized apologies & confirmations
    api/
      __init__.py             # Flask app factory & CORS
      routes.py               # Voice, agent, dashboard, and connector OAuth REST endpoints
  tests/                      # 41 pytest unit & integration tests

frontend/
  package.json
  vite.config.js
  index.html
  src/
    api/client.js             # Fetch client for /api endpoints
    hooks/useVoiceRecorder.js # MediaRecorder + live Web Audio level meter
    context/VyapariContext.jsx# React Context API state for voice, languages, dashboard, artifacts & connectors
    components/
      Sidebar.jsx             # Kirana navigation & live shop pulse
      VoiceDesk.jsx           # Voice-only desk (no text input box; Dictation & AI modes; dual language selectors)
      ArtifactPanel.jsx       # Claude-style right artifact inspector & SQL audit drawer
      DashboardViews.jsx      # Daily Khata, Stock & Inventory, Customer Udhaar, Sales & Expenses
      ConnectorsView.jsx      # Gmail & Google Sheets OAuth connection & action catalog
    styles/app.css            # Warm editorial ledger theme
```

## Run

### 1. Backend (Flask)

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env        # add SARVAM_API_KEY, and optionally GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
python seed_demo.py         # optional demo data
python app.py               # http://localhost:5000
python -m pytest            # 41 tests
```

Make sure OmniRoute is running on `http://localhost:20128/v1`.

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api -> localhost:5000)
```

## API

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Liveness and whether speech is configured |
| GET | `/api/languages` | 11 supported languages |
| POST | `/api/voice/transcribe` | Multipart `audio`, optional `language` (default auto-detect) |
| POST | `/api/voice/speak` | JSON `text`, `language` -> base64 audio |
| POST | `/api/agent/turn` | JSON `text`, `mode`, `session_id`, `user_id`, `input_language`, `reply_language` |
| POST | `/api/agent/voice-turn` | Multipart `audio` + same fields; returns transcript, reply, artifacts, audio |
| GET | `/api/dashboard/overview` | Today's sales, expenses, payment split, pending credit, low-stock items, 7-day trend |
| GET | `/api/dashboard/inventory` | Product catalog and recent stock movements |
| GET | `/api/dashboard/credits` | Customer credit balances and credit ledger history |
| GET | `/api/dashboard/transactions` | Recent sales (with line items) and expenses |
| GET | `/api/connectors` | List registered connectors, actions, and per-user connection status |
| POST | `/api/connectors/<slug>/connect` | Start OAuth flow and return `auth_url` |
| GET | `/api/connectors/oauth/callback` | Google OAuth2 callback that saves encrypted tokens |
| POST | `/api/connectors/<slug>/disconnect` | Disconnect and remove stored credentials |
| POST | `/api/connectors/<slug>/execute` | Execute a connector action directly |
