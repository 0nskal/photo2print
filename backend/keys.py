"""The Claude API key, kept in the system's own password store.

Windows Credential Manager, macOS Keychain or the Secret Service on Linux.
The key is never written to a file, a log or an API answer.
"""

from __future__ import annotations

import logging

import keyring
from keyring.errors import KeyringError

log = logging.getLogger("unflat")
SERVICE, USER = "Unflat", "claude-api-key"


class NoVault(Exception):
    """This system has no password store."""


def stored() -> str | None:
    try:
        return keyring.get_password(SERVICE, USER)
    except (KeyringError, RuntimeError):
        return None


def save(key: str) -> None:
    try:
        keyring.set_password(SERVICE, USER, key)
    except (KeyringError, RuntimeError) as exc:
        raise NoVault() from exc


def forget() -> None:
    try:
        keyring.delete_password(SERVICE, USER)
    except (KeyringError, RuntimeError):
        pass
