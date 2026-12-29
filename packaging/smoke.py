"""Tries the real installer on Windows or a Mac: install, make a model, update itself.

python packaging/smoke.py <installer> <folder with a newer version> <newer version>
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

setup, feed, newer = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
MAC = sys.platform == "darwin"
if MAC:
    home = Path.home() / "Applications" / "Unflat.app"
    exe, stamp = home / "Contents" / "MacOS" / "Unflat", home / "Contents" / "Resources" / "sq.version"
    INSTALL = ["installer", "-pkg", str(setup), "-target", "CurrentUserHomeDirectory"]
    KILL = ["pkill", "-9", "-x", "Unflat"]
else:
    home = Path(os.environ["LOCALAPPDATA"]) / "Unflat"
    exe, stamp = home / "current" / "Unflat.exe", home / "current" / "sq.version"
    INSTALL = [str(setup), "--silent"]
    KILL = ["taskkill", "/f", "/im", "Unflat.exe"]
data = Path(tempfile.mkdtemp())
env = {**os.environ, "UNFLAT_DATA_DIR": str(data), "UNFLAT_UPDATES": str(feed), "UNFLAT_PORT": "7899", "UNFLAT_DEMO_SECONDS": "1", "UNFLAT_ENGINE": "demo"}
URL = "http://127.0.0.1:7899"


class Claude(BaseHTTPRequestHandler):
    """Stands in for the Claude API and likes every key."""

    def do_GET(self):
        body = b'{"id": "claude", "type": "model", "display_name": "Claude", "created_at": "2026-01-01T00:00:00Z"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


api = HTTPServer(("127.0.0.1", 0), Claude)
threading.Thread(target=api.serve_forever, daemon=True).start()
env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{api.server_port}"


def call(path, body=None, form=None, method=None):
    headers, raw = {}, None
    if form is not None:
        raw = b"".join(f'--x\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in form.items()) + b"--x--\r\n"
        headers["Content-Type"] = "multipart/form-data; boundary=x"
    elif body is not None:
        raw, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    with urllib.request.urlopen(urllib.request.Request(URL + path, raw, headers, method=method), timeout=60) as r:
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
subprocess.run(INSTALL, check=True, timeout=180)
until("installed", exe.exists)
if MAC:
    until("the installer opens the app", lambda: urllib.request.urlopen("http://127.0.0.1:7870/api/state", timeout=5).read())
    subprocess.run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(home)], check=True)
subprocess.run(KILL, capture_output=True)
before = stamp.read_text("utf-8")
assert newer not in before

subprocess.Popen([str(exe), "--no-window"], env={**env, "UNFLAT_UPDATES": str(data)})  # nothing newer there
until("server answers", state)
assert json.loads(call("/api/key", {"key": "not-a-real-key"}))["own_key"]
subprocess.run(KILL, capture_output=True)
subprocess.Popen([str(exe), "--no-window"], env=env)
until("the key is still there after a restart", lambda: state()["own_key"], 30)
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
assert state()["own_key"]
assert not json.loads(call("/api/key", method="DELETE"))["own_key"]
print("ok: the key is still there too, and can be removed")
subprocess.run(KILL, capture_output=True)

subprocess.Popen([str(exe)], env={**env, "UNFLAT_UPDATES": str(data)})
until("window version answers", state)
time.sleep(12)
shot = Path("window.png").resolve()
if MAC:
    subprocess.run(["screencapture", "-x", str(shot)])
else:
    subprocess.run(["powershell", "-c", f"Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('{shot}')"])
until("window is still open", state)
