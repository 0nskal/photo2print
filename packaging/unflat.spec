# pyinstaller packaging/unflat.spec  ->  dist/Unflat/, on a Mac also dist/Unflat.app
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "unflat" / "desktop.py")],
    pathex=[str(ROOT), str(ROOT / "backend")],
    # the sandbox child imports these by their plain names, see backend/runner.py
    hiddenimports=["runner", "kit", "render"],
    datas=[(str(ROOT / "frontend"), "frontend"), (str(ROOT / "backend" / "demo"), "backend/demo")],
    excludes=["tkinter", "matplotlib", "pandas", "IPython", "pytest", "PyQt5", "PyQt6", "PySide6"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Unflat", console=False, icon=str(ROOT / "packaging" / "unflat.ico"))
files = COLLECT(exe, a.binaries, a.datas, name="Unflat")
if sys.platform == "darwin":
    version = re.search(r'__version__ = "(.+)"', (ROOT / "backend" / "__init__.py").read_text("utf-8"))[1]
    BUNDLE(
        files,
        name="Unflat.app",
        icon=str(ROOT / "packaging" / "unflat.icns"),
        bundle_identifier="io.github.0nskal.unflat",
        version=version,
        info_plist={
            "LSMinimumSystemVersion": "14.0",  # what the scipy packages are built for
            "NSHighResolutionCapable": True,
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},  # the window shows our own server
        },
    )
