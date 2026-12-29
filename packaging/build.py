"""python packaging/build.py <version> <out>

Builds the app for the system this runs on, and packs it with vpk (Velopack):
an installer, the package that updates are made from and the lists that go with it.
"""

import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC = sys.platform == "darwin"
# Apple Silicon and Intel get their own files, Windows was here first
CHANNEL = {"arm64": "mac-arm64", "x86_64": "mac-intel"}[platform.machine()] if MAC else "win"


def run(*args) -> None:
    print("+", *args, flush=True)
    subprocess.run([str(a) for a in args], check=True, cwd=ROOT)


def previous(version: str, out: Path) -> None:
    """Fetches the last release, so that vpk can also make a small update from it."""
    last = subprocess.run(["gh", "release", "view", "--json", "tagName", "--jq", ".tagName"], capture_output=True, text=True, cwd=ROOT).stdout.strip().removeprefix("v")
    if last and last != version:
        name = f"Unflat-{last}-full.nupkg" if CHANNEL == "win" else f"Unflat-{last}-{CHANNEL}-full.nupkg"
        got = subprocess.run(["gh", "release", "download", f"v{last}", "--pattern", name, "--dir", str(out)], cwd=ROOT).returncode == 0
        print("previous version:", name if got else f"none for {CHANNEL}")


def pack(version: str, out: Path) -> None:
    common = ["--packId", "Unflat", "--packTitle", "Unflat", "--packAuthors", "Unflat", "--packVersion", version, "--channel", CHANNEL, "--noPortable", "--outputDir", out]
    if not MAC:
        run("vpk", "pack", *common, "--packDir", "dist/Unflat", "--mainExe", "Unflat.exe", "--icon", "packaging/unflat.ico", "--framework", "webview2")
        return
    # "-" is a signature without a certificate. Apple Silicon starts nothing unsigned.
    run("vpk", "pack", *common, "--packDir", "dist/Unflat.app", "--mainExe", "Unflat", "--signAppIdentity", "-")
    for_this_user(next(out.glob(f"*{CHANNEL}*.pkg")))


def for_this_user(pkg: Path) -> None:
    """Install to the user's own Applications folder: no password, now or with any update."""
    with tempfile.TemporaryDirectory() as tmp:
        inside = Path(tmp) / "pkg"
        run("pkgutil", "--expand", pkg, inside)
        dist = inside / "Distribution"
        text = dist.read_text("utf-8")
        assert 'enable_localSystem="true"' in text, text
        dist.write_text(text.replace('enable_localSystem="true"', 'enable_localSystem="false"'), "utf-8")
        (script,) = inside.glob("*/Scripts/postinstall")
        script.write_text('#!/bin/sh\nopen "$2/Unflat.app"\nexit 0\n', "utf-8")
        pkg.unlink()
        run("pkgutil", "--flatten", inside, pkg)


if __name__ == "__main__":
    version, out = sys.argv[1], Path(sys.argv[2]).resolve()
    shutil.rmtree(ROOT / "dist", ignore_errors=True)
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "packaging/unflat.spec")
    out.mkdir(parents=True, exist_ok=True)
    previous(version, out)
    pack(version, out)
    # a pretend newer version, to test updating
    feed = out.with_name("feed")
    shutil.copytree(out, feed)
    pack("99.0.0", feed)
    for folder in (out, feed):
        print(folder, *sorted(f"{f.name} {f.stat().st_size}" for f in folder.iterdir()), sep="\n  ")
