"""python packaging/publish.py <folder made by vpk pack> <version> <commit>

Publishes the release with gh. `vpk upload github` does the same but took over
20 minutes per file on GitHub's own machines.
"""

import json
import subprocess
import sys
from pathlib import Path


def files(out: Path, version: str) -> list[Path]:
    """What this version consists of. The folder also holds the previous one, which the delta was made from."""
    feed = out / "releases.win.json"
    assets = [a for a in json.loads(feed.read_text("utf-8-sig"))["Assets"] if a["Version"] == version]
    assert assets, f"no {version} in {feed}"
    feed.write_text(json.dumps({"Assets": assets}), "utf-8")
    built = json.loads((out / "assets.win.json").read_text("utf-8-sig"))
    found = [feed, *(out / a["RelativeFileName"] for a in built if not a["RelativeFileName"].endswith(".zip"))]
    names = {f.name for f in found}
    assert {"Unflat-win-Setup.exe", *(a["FileName"] for a in assets)} <= names, names
    return found


if __name__ == "__main__":
    out, version, commit = sys.argv[1:]
    # gh keeps it a draft until every file is up, so nobody gets half a release
    subprocess.run(["gh", "release", "create", f"v{version}", *map(str, files(Path(out), version)), "--title", f"Unflat {version}", "--notes", "", "--target", commit], check=True, timeout=900)
