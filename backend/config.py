"""Limits and paths shared by the API and the worker."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"

REPO = "https://github.com/0nskal/unflat"
HOST = "127.0.0.1"
PORT = int(os.environ.get("UNFLAT_PORT", "7870"))
# extra host names the page may be opened under, e.g. behind a private proxy
HOSTS = {"127.0.0.1", "localhost", "::1"} | {h.strip().lower() for h in os.environ.get("UNFLAT_HOSTS", "").split(",") if h.strip()}

DATA_DIR = Path(os.environ.get("UNFLAT_DATA_DIR") or Path.home() / ".unflat")

MAX_PHOTOS = 4
MAX_UPLOAD_MB = 20
MAX_MODEL_MB = 60
MIN_SIDE_PX = 64
MAX_SIDE_PX = 1568  # more pixels cost tokens and do not help Claude see better
PHOTO_FORMATS = {"PNG", "JPEG", "WEBP"}
MODEL_FORMATS = {".stl", ".3mf", ".obj"}
MAX_SIZE_MM = 1000
MAX_TEXT = 2000
