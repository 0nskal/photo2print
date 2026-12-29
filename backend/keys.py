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


_known: list[str | None] = []  # asked once per run, because a Mac may ask the user each time


def stored() -> str | None:
    if not _known:
        try:
            _known.append(keyring.get_password(SERVICE, USER))
        except (KeyringError, RuntimeError):
            _known.append(None)
    return _known[0]


def save(key: str) -> None:
    try:
        keyring.set_password(SERVICE, USER, key)
    except (KeyringError, RuntimeError) as exc:
        raise NoVault() from exc
    _known[:] = [key]


def forget() -> None:
    try:
        keyring.delete_password(SERVICE, USER)
    except (KeyringError, RuntimeError):
        pass
    _known[:] = [None]
