from __future__ import annotations

from flask import Flask
from flask_cors import CORS

from ..config import Settings
from ..container import Container, build_container
from .routes import bp


def create_app(container: Container | None = None) -> Flask:
    container = container or build_container(Settings.from_env())
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.extensions["container"] = container
    CORS(app, resources={r"/api/*": {"origins": list(container.settings.cors_origins)}})
    app.register_blueprint(bp)
    return app
