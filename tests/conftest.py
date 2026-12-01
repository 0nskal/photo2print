import io
import os
import tempfile

# must be set before the backend is imported
os.environ["P2P_MOCK_SECONDS"] = "1"
os.environ["P2P_DATA_DIR"] = tempfile.mkdtemp(prefix="p2p-tests-")

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import create_app
from backend.engines import EngineChoice
from backend.engines.mock import MockEngine


@pytest.fixture()
def client():
    app = create_app(EngineChoice(MockEngine(), "mock"))
    with TestClient(app) as c:
        yield c


def png_bytes(size=(256, 256), color=(200, 90, 60), fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture()
def photo():
    return png_bytes()
