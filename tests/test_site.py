"""The website builds, in both languages, and its button leads to the newest installer."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_site_builds(tmp_path):
    out = tmp_path / "site"
    subprocess.run([sys.executable, str(ROOT / "site" / "build.py"), str(out)], check=True)
    for page in (out / "index.html", out / "pl" / "index.html"):
        html = page.read_text("utf-8")
        assert html.count("releases/latest/download/Unflat-win-Setup.exe") >= 3
        # everything the page loads is part of it
        for path in re.findall(r'(?:src|href)="([^":#]+?)(?:\?[^"]*)?"', html):
            assert (page.parent / path).exists(), path
        for path in json.loads(re.search(r'importmap">(.+?)</script>', html).group(1))["imports"].values():
            assert path.startswith(("./", "../")) and (page.parent / path).exists(), path


def test_every_text_has_both_languages():
    texts = json.loads((ROOT / "site" / "texts.json").read_text("utf-8"))
    template = (ROOT / "site" / "template.html").read_text("utf-8") + (ROOT / "site" / "build.py").read_text("utf-8")
    for key, pair in texts.items():
        assert len(pair) == 2 and all(pair), key
        assert key in template, f"unused text: {key}"
