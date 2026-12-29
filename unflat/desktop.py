"""The app for Windows and Mac: the same local server, shown in its own window.

``Unflat --sandbox ...`` is how the app starts itself again to run a
generated script in a separate process, see ``backend/sandbox.py``.
"""

from __future__ import annotations

import sys


def main() -> None:
    if sys.argv[1:2] == ["--sandbox"]:
        del sys.argv[1]
        import runner  # bundled from backend/

        runner.main()
        return

    import velopack

    velopack.App().run()  # finishes installing and updating, may end the process here

    import argparse
    import json
    import logging
    import os
    import socket
    import threading
    import urllib.request

    parser = argparse.ArgumentParser(prog="Unflat")
    parser.add_argument("--no-window", action="store_true", help="only run the server")
    args, _ = parser.parse_known_args()

    from backend import config

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=config.DATA_DIR / "unflat.log", filemode="w", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def running() -> bool:
        """Another copy is open: bring its window forward."""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{config.PORT}/api/state", timeout=2) as r:
                json.load(r)["engine"]
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{config.PORT}/api/show", method="POST"), timeout=2)
            return True
        except (OSError, ValueError, KeyError):
            return False

    if running():
        return
    sock = socket.socket()
    if sys.platform != "win32":  # there it would let two programs share the port
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # free right after a restart
    try:
        sock.bind((config.HOST, config.PORT))
    except OSError:
        sock.bind((config.HOST, 0))  # someone else has the port

    import uvicorn

    from backend.app import create_app
    from backend.updates import Updates

    updates, closed, again, window = Updates(), threading.Event(), threading.Event(), None

    def restart() -> None:
        again.set()
        closed.set()
        if window:
            window.destroy()

    def show() -> None:
        if window:
            window.restore()
            window.show()

    app = create_app(updates=updates, restart=restart, show=show)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, name="server")
    thread.start()
    updates.start()
    try:
        if args.no_window:
            closed.wait()
        else:
            import webview

            webview.settings["ALLOW_DOWNLOADS"] = True
            window = webview.create_window("Unflat", f"http://127.0.0.1:{sock.getsockname()[1]}/", width=1360, height=880, min_size=(860, 600), background_color="#F7F8F9")
            webview.start(private_mode=False, storage_path=str(config.DATA_DIR / "window"))
    finally:
        server.should_exit = True
        server.force_exit = True
        thread.join(15)
        updates.finish(restart=again.is_set())
        logging.shutdown()
        os._exit(0)  # a request to Claude may still hold a thread


if __name__ == "__main__":
    main()
