"""python packaging/publish.py <folder with a packed folder per system> <version> <commit>

Publishes the release with gh. `vpk upload github` does the same but took over
20 minutes per file on GitHub's own machines.
"""

import json
import subprocess
import sys
from pathlib import Path


def files(out: Path, version: str) -> list[Path]:
    """What this version consists of. The folder also holds the previous one, which the delta was made from."""
    (feed,) = out.glob("releases.*.json")
    channel = feed.name.split(".")[1]
    assets = [a for a in json.loads(feed.read_text("utf-8-sig"))["Assets"] if a["Version"] == version]
    assert assets, f"no {version} in {feed}"
    feed.write_text(json.dumps({"Assets": assets}), "utf-8")
    built = json.loads((out / f"assets.{channel}.json").read_text("utf-8-sig"))
    found = [feed, *(out / a["RelativeFileName"] for a in built)]
    names = {f.name for f in found}
    assert {a["FileName"] for a in assets} <= names and any("Setup" in n for n in names), names
    return found


if __name__ == "__main__":
    out, version, commit = sys.argv[1:]
    # gh keeps it a draft until every file is up, so nobody gets half a release
    subprocess.run(["gh", "release", "create", f"v{version}", *(str(f) for system in sorted(Path(out).iterdir()) for f in files(system, version)), "--title", f"Unflat {version}", "--notes", "", "--target", commit], check=True, timeout=900)
