# pyinstaller packaging/unflat.spec  ->  dist/Unflat/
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
COLLECT(exe, a.binaries, a.datas, name="Unflat")
