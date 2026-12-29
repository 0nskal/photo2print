"""The installed app keeps itself up to date.

New versions come from GitHub Releases. They are downloaded in the background
and put in place when the app closes, so nobody has to do anything.
"""

from __future__ import annotations

import logging
import os
import sys
import threading

from . import config

log = logging.getLogger("unflat")
EVERY_S = 6 * 3600


class Updates:
    def __init__(self) -> None:
        self.ready: str | None = None  # version that is downloaded and waiting
        self._info = None
        self._manager = None
        self._stop = threading.Event()

    def start(self) -> None:
        import velopack

        # a folder or address of our own, for trying updates out before a release
        source = os.environ.get("UNFLAT_UPDATES") or velopack.GithubSource(config.REPO)
        try:
            self._manager = velopack.UpdateManager(source)
        except Exception as exc:  # not started from an installed copy
            log.info("No updates here: %s", exc)
            return
        threading.Thread(target=self._loop, daemon=True, name="updates").start()

    def _loop(self) -> None:
        while not self._stop.is_set() and not self.ready:
            try:
                info = self._manager.check_for_updates()
                if info:
                    self._manager.download_updates(info)
                    self._info, self.ready = info, info.TargetFullRelease.Version
                    log.info("Version %s is ready", self.ready)
            except Exception as exc:  # offline, GitHub is down: try again later
                log.info("Checking for updates failed: %s", exc)
            self._stop.wait(EVERY_S)

    def finish(self, restart: bool) -> None:
        """Last thing before the app exits."""
        self._stop.set()
        if self._info:
            self._manager.wait_exit_then_apply_updates(self._info, True, restart, sys.argv[1:] if restart else [])
