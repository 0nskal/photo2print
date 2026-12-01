"""``python -m photo2print``: start the server on 127.0.0.1 and open the browser."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
import webbrowser

import uvicorn

from . import config


def main() -> None:
    parser = argparse.ArgumentParser(prog="photo2print", description="Photo to 3D-printable model, locally.")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--demo", action="store_true", help="shortcut for P2P_ENGINE=mock")
    args = parser.parse_args()
    if args.demo:
        os.environ["P2P_ENGINE"] = "mock"

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from .app import create_app  # after the env is set: engine choice reads it
    from .jobs import purge_data_dir

    purge_data_dir()
    app = create_app()
    url = f"http://{config.HOST}:{config.PORT}/"
    if not args.no_browser and not os.environ.get("P2P_NO_BROWSER"):
        threading.Thread(target=lambda: (time.sleep(1.0), webbrowser.open(url)), daemon=True).start()
    print(f"Photo2Print ({app.state.manager.engine.name} engine) at {url}")
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="warning")
