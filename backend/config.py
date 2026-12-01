"""Limits and paths shared by the API and the job runner."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"

HOST = "127.0.0.1"
PORT = int(os.environ.get("P2P_PORT", "7870"))

MAX_UPLOAD_MB = 20
MIN_SIDE_PX = 64
MAX_SIDE_PX = 2048  # larger photos are scaled down, the engines resize anyway
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}

KEEP_JOBS = 20
DATA_DIR = Path(os.environ.get("P2P_DATA_DIR") or Path(tempfile.gettempdir()) / "photo2print-jobs")

# name -> (min, max) for numeric settings
RANGES = {
    "steps": (10, 100),
    "guidance": (1.0, 10.0),
    "target_mm": (0.0, 1000.0),
}
OCTREE_VALUES = (256, 384, 512)
MAX_FACES_RANGE = (1_000, 2_000_000)  # 0 is allowed on top of this: keep the raw mesh
SEED_MAX = 2**31 - 1
