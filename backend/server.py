"""``python -m unflat``: start the server on 127.0.0.1 and open the browser."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
import webbrowser

import uvicorn

from . import config
from .engines import NAMES


def main() -> None:
    parser = argparse.ArgumentParser(prog="unflat", description="Turns a photo into a 3D model you can print, with Claude.")
    parser.add_argument("--engine", choices=NAMES, help="how to reach Claude (default: UNFLAT_ENGINE or auto)")
    parser.add_argument("--demo", action="store_true", help="same as --engine demo")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()
    if args.demo or args.engine:
        os.environ["UNFLAT_ENGINE"] = "demo" if args.demo else args.engine

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from .app import create_app  # after the environment is set: the engine choice reads it

    app = create_app()
    url = f"http://{config.HOST}:{config.PORT}/"
    if not args.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.0), webbrowser.open(url)), daemon=True).start()
    print(f"Unflat ({app.state.projects.choice.engine.name}) at {url}")
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="warning")
