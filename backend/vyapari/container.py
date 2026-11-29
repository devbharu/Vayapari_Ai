"""Composition root: the only place concrete classes are wired together."""
from __future__ import annotations

from dataclasses import dataclass

from .agent.agent import VyapariAgent
from .agent.artifacts import ArtifactBuilder
from .agent.audit import AuditRepository
from .agent.catalog import CatalogRepository
from .agent.memory import SessionMemory
from .agent.plan_parser import PlanParser
from .config import Settings
from .connectors import (
    ConnectorRegistry,
    ConnectorSessionManager,
    CredentialStore,
    GmailConnector,
    GoogleOAuthProvider,
    GoogleSheetsConnector,
    TokenCipher,
)
from .db.dashboard import DashboardRepository
from .db.database import Database
from .llm.base import LlmClient
from .llm.omniroute import OmniRouteClient
from .llm.prompts import PromptBuilder
from .speech.base import SpeechError, SpeechToText, TextToSpeech
from .speech.languages import LanguageRegistry
from .speech.sarvam import SarvamSpeechToText, SarvamTextToSpeech
from .sql.executor import SafeSqlExecutor


@dataclass
class Container:
    settings: Settings
    database: Database
    dashboard: DashboardRepository
    languages: LanguageRegistry
    connectors: ConnectorSessionManager
    agent: VyapariAgent
    stt: SpeechToText | None
    tts: TextToSpeech | None


def build_container(
    settings: Settings,
    *,
    llm: LlmClient | None = None,
    stt: SpeechToText | None = None,
    tts: TextToSpeech | None = None,
    connector_sessions: ConnectorSessionManager | None = None,
) -> Container:
    database = Database(settings.db_path)
    database.initialise()
    dashboard = DashboardRepository(database)

    if connector_sessions is None:
        key_file = settings.db_path.parent / ".connector.key"
        cipher = TokenCipher(settings.connector_encryption_key or None, key_file=key_file)
        cred_store = CredentialStore(database, cipher)
        google_oauth = GoogleOAuthProvider(settings)
        registry = ConnectorRegistry()
        registry.register(GmailConnector(google_oauth))
        registry.register(GoogleSheetsConnector(google_oauth))
        connector_sessions = ConnectorSessionManager(registry, cred_store, settings.google_redirect_uri)

    executor = SafeSqlExecutor(database, settings.sql_max_rows, settings.sql_timeout_ms)
    agent = VyapariAgent(
        llm=llm or OmniRouteClient(settings),
        executor=executor,
        prompts=PromptBuilder(),
        parser=PlanParser(),
        catalog=CatalogRepository(database),
        audit=AuditRepository(database),
        artifacts=ArtifactBuilder(),
        memory=SessionMemory(),
        connectors=connector_sessions,
    )
    return Container(
        settings=settings,
        database=database,
        dashboard=dashboard,
        languages=LanguageRegistry(settings.default_language),
        connectors=connector_sessions,
        agent=agent,
        stt=stt if stt is not None else _optional(SarvamSpeechToText, settings),
        tts=tts if tts is not None else _optional(SarvamTextToSpeech, settings),
    )


def _optional(factory, settings):
    try:
        return factory(settings)
    except SpeechError:  # missing SARVAM_API_KEY: the app still runs, voice endpoints report it
        return None
