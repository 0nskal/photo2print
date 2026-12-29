"""The HTTP API from the first photo to the download."""
import json
import re
from pathlib import Path

import pytest

from backend import mesh
from backend.engines import DemoEngine
from backend.engines.base import EngineError
from tests.conftest import BRACKET, code, engine_with, finished, png


def create(client, photos=1, **settings):
    files = [("photos", ("a.png", png(), "image/png"))] * photos
    return client.post("/api/projects", files=files or None, data={"settings": json.dumps(settings)})


@pytest.fixture()
def made(start):
    """A finished bracket and the client it lives in."""
    engine = engine_with(code(BRACKET), code(BRACKET.replace("14)", "24)"), "Longer peg."))
    c = start(engine)
    r = create(c, quality="draft", note="a bracket")
    assert r.status_code < 300, r.text
    p = finished(c, r.json()["id"])
    assert p["run"] is None, p["run"]
    return c, p, engine


def test_photo_to_files(made):
    c, p, _ = made
    v = p["versions"][0]
    assert (p["title"], v["n"], v["kind"], v["note"]) == ("Bracket", 1, "first", "Here it is.")
    base = f"/api/projects/{p['id']}"
    assert c.get(f"{base}/v/1/model.glb").content[:4] == b"glTF"
    for name in ("print.3mf", "print.stl", "print.obj", "print.py", "thumb.png"):
        r = c.get(f"{base}/v/1/{name}")
        assert r.status_code == 200 and len(r.content) > 100, name
    assert "bracket" in c.get(f"{base}/v/1/print.3mf").headers["content-disposition"]
    assert c.get(f"{base}/v/7/model.glb").status_code == 404
    assert c.get("/api/state").json()["projects"][0]["title"] == "Bracket"


def test_events_end_when_the_work_is_done(start, monkeypatch):
    monkeypatch.setenv("UNFLAT_DEMO_SECONDS", "1")  # the stream looks every 0.15 s, shorter stages can slip by
    c = start(DemoEngine())
    pid = create(c, lang="pl").json()["id"]
    with c.stream("GET", f"/api/projects/{pid}/events") as r:
        seen = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]
    stages = {p["run"].get("stage") for p in seen if p["run"]}
    assert {"look", "build", "check"} <= stages
    assert seen[-1]["run"] is None and seen[-1]["title"] == "Gumowa kaczka"


def test_change_sends_the_model_and_the_spot(made):
    c, p, engine = made
    base = f"/api/projects/{p['id']}"
    r = c.post(f"{base}/change", json={"text": "longer peg", "version": 1, "spots": [{"part": "Peg", "at": [0, 0, 20], "normal": [0, 0, 1]}]})
    assert r.status_code < 300, r.text
    p = finished(c, p["id"])
    assert [v["n"] for v in p["versions"]] == [1, 2]
    assert p["versions"][1]["report"]["dims"][2] == pytest.approx(30, abs=0.1)
    text = engine._chat.asked[1][-1]["text"]
    assert "longer peg" in text and "Peg" in text and "param(" in text


def test_sliders_replace_the_last_slider_version(made):
    c, p, _ = made
    url = f"/api/projects/{p['id']}/tune"
    first = c.post(url, json={"version": 1, "values": {"wide": 40}}).json()
    second = c.post(url, json={"version": 2, "values": {"wide": 50}}).json()
    assert len(first["versions"]) == len(second["versions"]) == 2
    assert second["versions"][1]["report"]["dims"][0] == pytest.approx(50, abs=0.1)
    assert second["versions"][1]["rev"] != first["versions"][1]["rev"]
    far = c.post(url, json={"version": 1, "values": {"wide": 400}}).json()
    assert far["versions"][-1]["report"]["dims"][0] == pytest.approx(60, abs=0.1)  # stops at the end of the slider
    assert c.post(url, json={"version": 1, "values": {"tall": 4}}).json()["code"] == "bad_param"


@pytest.mark.parametrize("op, bigger", [("add", True), ("cut", False)])
@pytest.mark.parametrize("shape", ["cylinder", "box", "sphere"])
def test_shapes_by_hand(made, op, bigger, shape):
    c, p, _ = made
    body = {"version": 1, "op": op, "shape": shape, "size": 5, "depth": 4, "at": [10, 0, 6], "normal": [0, 0, 1], "color": "#ff0000", "piece": "main"}
    r = c.post(f"/api/projects/{p['id']}/shape", json=body)
    assert r.status_code < 300, r.text
    before, after = (v["report"]["volume_cm3"] for v in r.json()["versions"])
    assert (after > before) == bigger and after != before


def test_strength(made):
    c, p, _ = made
    body = {"version": 1, "piece": "main", "at": [0, 0, 20], "direction": [0, 0, -1], "kg": 2, "held": "base", "material": "pla"}
    r = c.post(f"/api/projects/{p['id']}/stress", json=body).json()
    assert r["holds_kg"] > 10 and r["v"] and r["bend"]
    assert c.post(f"/api/projects/{p['id']}/stress", json={**body, "piece": "nope"}).json()["code"] == "unknown_piece"


def test_own_model_can_be_opened(start, bracket):
    c = start(DemoEngine())
    stl = mesh.download(bracket, "stl").read_bytes()
    r = c.post("/api/projects", files={"model": ("Old bracket.stl", stl)}, data={"settings": "{}"})
    assert r.status_code < 300, r.text
    v = r.json()["versions"][0]
    assert v["kind"] == "import" and v["report"]["dims"] == pytest.approx([30, 20, 20], abs=0.1)
    assert c.post("/api/projects", files={"model": ("a.stl", b"junk")}, data={"settings": "{}"}).json()["code"] in ("unreadable_model", "open_model")


def test_error_then_retry(start):
    c = start(engine_with(EngineError("slow down", "rate_limit"), code(BRACKET)))
    pid = create(c, quality="draft").json()["id"]
    assert finished(c, pid)["run"]["code"] == "rate_limit"
    assert c.post(f"/api/projects/{pid}/retry").status_code < 300
    assert len(finished(c, pid)["versions"]) == 1


def test_stop_and_survive_a_restart(start, monkeypatch):
    monkeypatch.setenv("UNFLAT_DEMO_SECONDS", "20")
    c = start(DemoEngine())
    pid = create(c).json()["id"]
    assert c.post(f"/api/projects/{pid}/change", json={"text": "x", "version": 1}).status_code >= 400
    c.post(f"/api/projects/{pid}/stop")
    assert finished(c, pid)["run"]["code"] == "cancelled"
    again = start(DemoEngine())
    assert [p["id"] for p in again.get("/api/state").json()["projects"]] == [pid]


def test_rename_and_delete(made):
    c, p, _ = made
    url = f"/api/projects/{p['id']}"
    c.patch(url, json={"title": "Shelf"})
    assert c.get(url).json()["title"] == "Shelf"
    assert c.delete(url).status_code < 300 and c.get(url).status_code == 404


def test_bad_uploads(start):
    c = start(DemoEngine())
    post = lambda raw: c.post("/api/projects", files=[("photos", ("a.png", raw, "image/png"))], data={"settings": "{}"}).json()["code"]
    assert post(b"not a photo") == "bad_photo"
    assert post(png((40, 300))) == "photo_too_small"
    assert create(c, photos=0).json()["code"] == "nothing_given"
    assert create(c, photos=5).json()["code"] == "too_many_photos"
    assert create(c, quality="ultra").status_code == 422
    assert create(c, size_mm=-4).status_code == 422


def test_other_sites_cannot_use_the_server(start):
    c = start(DemoEngine())
    assert c.get("/api/state", headers={"Host": "evil.example"}).status_code >= 400
    assert c.post("/api/projects", headers={"Origin": "https://evil.example"}, data={"settings": '{"note":"x"}'}).status_code >= 400
    assert c.get("/api/projects/..%2f..%2fetc").status_code == 404


def test_page_and_translations():
    front = Path("frontend")
    pl, en = (json.loads((front / f"i18n/{x}.json").read_text("utf-8")) for x in ("pl", "en"))
    assert pl.keys() == en.keys()
    for key in pl:
        assert set(re.findall(r"\{\w+\}", pl[key])) == set(re.findall(r"\{\w+\}", en[key])), key
    used = set()
    for f in [*front.glob("js/*.js"), front / "index.html"]:
        text = f.read_text("utf-8")
        text = re.sub(r"<a [^>]*>", "", text)  # a link the user may click is fine
        assert not re.search(r"""(?:src|href|from|import)\s*[=(]?\s*["']https?://""", text), f"{f} loads something from the internet"
        used |= set(re.findall(r'\bt\("([a-z0-9.\-]+)"', text)) | set(re.findall(r'data-i18n="([^"]+)"', text))
    assert used <= pl.keys(), used - pl.keys()
