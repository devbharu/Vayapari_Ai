"""Fernet-based encryption for persisted OAuth tokens."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class TokenCipher:
    """Encrypts and decrypts JSON credential payloads at rest."""

    def __init__(self, key: str | bytes | None = None, key_file: Path | None = None):
        raw_key = self._resolve_key(key, key_file)
        self._fernet = Fernet(raw_key)

    def encrypt_json(self, payload: dict[str, Any]) -> str:
        encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return self._fernet.encrypt(encoded).decode("ascii")

    def decrypt_json(self, token: str) -> dict[str, Any]:
        try:
            raw = self._fernet.decrypt(token.encode("ascii"))
        except (InvalidToken, ValueError) as exc:
            raise ValueError("Stored connector credentials could not be decrypted.") from exc
        return json.loads(raw.decode("utf-8"))

    @staticmethod
    def _resolve_key(key: str | bytes | None, key_file: Path | None) -> bytes:
        if key:
            return key.encode("ascii") if isinstance(key, str) else key
        if key_file is not None:
            key_file.parent.mkdir(parents=True, exist_ok=True)
            if key_file.exists():
                existing = key_file.read_text(encoding="ascii").strip()
                if existing:
                    return existing.encode("ascii")
            generated = Fernet.generate_key()
            key_file.write_text(generated.decode("ascii"), encoding="ascii")
            return generated
        return Fernet.generate_key()
