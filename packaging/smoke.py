"""Tries the real installer on Windows: install, make a model, update itself.

python packaging/smoke.py <Setup.exe> <folder with a newer version> <newer version>
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

setup, feed, newer = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
home = Path(os.environ["LOCALAPPDATA"]) / "Unflat"
exe, stamp = home / "current" / "Unflat.exe", home / "current" / "sq.version"
data = Path(tempfile.mkdtemp())
env = {**os.environ, "UNFLAT_DATA_DIR": str(data), "UNFLAT_UPDATES": str(feed), "UNFLAT_PORT": "7899", "UNFLAT_DEMO_SECONDS": "1", "UNFLAT_ENGINE": "demo"}
URL = "http://127.0.0.1:7899"


def call(path, body=None, form=None):
    headers, raw = {}, None
    if form is not None:
        raw = b"".join(f'--x\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in form.items()) + b"--x--\r\n"
        headers["Content-Type"] = "multipart/form-data; boundary=x"
    elif body is not None:
        raw, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    with urllib.request.urlopen(urllib.request.Request(URL + path, raw, headers), timeout=60) as r:
        return r.read()


def until(what, check, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if value := check():
                print("ok:", what, flush=True)
                return value
        except OSError:
            pass
        time.sleep(0.5)
    log = data / "unflat.log"
    print(log.read_text("utf-8")[-4000:] if log.exists() else "no log")
    sys.exit(f"FAILED: {what}")


state = lambda: json.loads(call("/api/state"))
subprocess.run([str(setup), "--silent"], check=True, timeout=180)
until("installed", exe.exists)
subprocess.run(["taskkill", "/f", "/im", "Unflat.exe"], capture_output=True)
before = stamp.read_text("utf-8")
assert newer not in before

subprocess.Popen([str(exe), "--no-window"], env=env)
until("server answers", state)
pid = json.loads(call("/api/projects", form={"settings": '{"note": "a duck"}'}))["id"]
done = until("model is built by the bundled sandbox", lambda: (p := json.loads(call(f"/api/projects/{pid}")))["run"] is None and p, 120)
assert done["versions"][0]["report"]["dims"][2] > 60
for kind in ("3mf", "stl", "obj"):
    assert len(call(f"/api/projects/{pid}/v/1/print.{kind}")) > 10000
json.loads(call(f"/api/projects/{pid}/stress", {"version": 1, "piece": "main", "at": [0, 0, 70], "direction": [0, 0, -1], "kg": 1, "held": "base", "material": "pla"}))
print("ok: files and strength check")

until("newer version downloaded", lambda: state()["update"] == newer)
call("/api/update", {})
until("newer version installed", lambda: stamp.exists() and newer in stamp.read_text("utf-8"))
until("app is back after the update", lambda: state()["update"] is None)
assert state()["projects"][0]["id"] == pid
print("ok: models are still there")
subprocess.run(["taskkill", "/f", "/im", "Unflat.exe"], capture_output=True)

subprocess.Popen([str(exe)], env={**env, "UNFLAT_UPDATES": str(data)})
until("window version answers", state)
time.sleep(12)
shot = Path("window.png").resolve()
subprocess.run(["powershell", "-c", f"Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('{shot}')"])
until("window is still open", state)
