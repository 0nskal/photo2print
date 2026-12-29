"""The Claude API key, kept in the system's own password store.

Windows Credential Manager, macOS Keychain or the Secret Service on Linux.
The key is never written to a file, a log or an API answer.
"""

from __future__ import annotations

import logging
import subprocess
import sys

import keyring
from keyring.errors import KeyringError

log = logging.getLogger("unflat")
SERVICE, USER = "Unflat", "claude-api-key"


class NoVault(Exception):
    """This system has no password store."""


_known: list[str | None] = []  # asked once per run


class Keychain:
    """The macOS Keychain, through Apple's own command.

    The Keychain remembers which program saved a password. Without a paid
    signature every update of ours counts as a new program, and the user would
    have to type their password each time. The command stays the same.
    """

    @staticmethod
    def _security(*args: str, commands: str | None = None) -> str:
        try:
            done = subprocess.run(["/usr/bin/security", *args], input=commands, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise KeyringError("The Keychain does not answer.") from exc
        if done.returncode:
            raise KeyringError(done.stderr.strip()[:200])
        return done.stdout

    def get_password(self, service: str, user: str) -> str | None:
        return self._security("find-generic-password", "-s", service, "-a", user, "-w").strip() or None

    def set_password(self, service: str, user: str, password: str) -> None:
        # over stdin and in hex: arguments can be seen by other programs, and quotes cannot break it
        self._security("-i", commands=f"add-generic-password -U -s {service} -a {user} -X {password.encode().hex()}\n")
        if self.get_password(service, user) != password:  # "-i" does not report a failure
            raise KeyringError("The Keychain did not keep the key.")

    def delete_password(self, service: str, user: str) -> None:
        self._security("delete-generic-password", "-s", service, "-a", user)


vault = Keychain() if sys.platform == "darwin" else keyring


def stored() -> str | None:
    if not _known:
        try:
            _known.append(vault.get_password(SERVICE, USER))
        except (KeyringError, RuntimeError):
            _known.append(None)
    return _known[0]


def save(key: str) -> None:
    try:
        vault.set_password(SERVICE, USER, key)
    except (KeyringError, RuntimeError) as exc:
        raise NoVault() from exc
    _known[:] = [key]


def forget() -> None:
    try:
        vault.delete_password(SERVICE, USER)
    except (KeyringError, RuntimeError):
        pass
    _known[:] = [None]
