import json
import time

import pytest

from conftest import png_bytes


def submit(client, photo, settings=None, files=None):
    files = files or {"front": ("front.png", photo, "image/png")}
    data = {"settings": json.dumps(settings)} if settings is not None else {}
    return client.post("/api/jobs", files=files, data=data)


def read_events(client, job_id):
    events = []
    with client.stream("GET", f"/api/jobs/{job_id}/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_health(client):
    h = client.get("/api/health").json()
    assert h["engine"] == "mock" and h["ready"] is True
    assert h["gpu"] is None
    assert h["models"] == {"single": "installed", "multi": "installed"}
    assert h["version"]


def test_full_job_single(client, photo):
    r = submit(client, photo, {"mode": "single", "steps": 10, "octree_resolution": 256, "seed": 7})
    assert r.status_code == 200
    job_id = r.json()["job_id"]
    events = read_events(client, job_id)
    stages = [e["stage"] for e in events]
    assert stages[-1] == "done"
    assert {"diffusion", "decoding", "postprocess"} <= set(stages)

    progress = [e["progress"] for e in events]
    assert progress == sorted(progress), "overall progress must never go backwards"
    assert progress[-1] == 1.0
    for e in events[:-1]:
        assert 0 <= e["progress"] <= 1 and 0 <= e["stage_progress"] <= 1

    done = events[-1]
    s = done["stats"]
    assert s["watertight"] is True
    assert s["seed"] == 7
    assert s["faces"] > 1000 and s["dims_unit"] == "model"
    assert set(done["files"]) == {"stl", "glb", "obj"}

    for kind, url in done["files"].items():
        got = client.get(url)
        assert got.status_code == 200 and len(got.content) > 1000, kind
    assert client.get(done["files"]["stl"] + "?download=1").headers["content-disposition"].startswith("attachment")


def test_same_seed_same_model(client, photo):
    sizes = []
    for _ in range(2):
        job = submit(client, photo, {"steps": 10, "seed": 123}).json()["job_id"]
        done = read_events(client, job)[-1]
        sizes.append(done["stats"]["faces"])
    assert sizes[0] == sizes[1]


def test_target_mm_and_face_cap(client, photo):
    job = submit(client, photo, {"steps": 10, "max_faces": 20000, "target_mm": 80, "seed": 1}).json()["job_id"]
    s = read_events(client, job)[-1]["stats"]
    assert s["dims_unit"] == "mm"
    assert max(s["dims"]) == pytest.approx(80, abs=0.1)
    assert s["faces"] <= 20000 * 1.02
    assert s["raw_faces"] > s["faces"]


def test_multi_mode(client, photo):
    files = {v: (f"{v}.png", photo, "image/png") for v in ("front", "left", "right")}
    job = submit(client, photo, {"mode": "multi", "steps": 10}, files=files).json()["job_id"]
    assert read_events(client, job)[-1]["stage"] == "done"


def test_cancel_running(client, photo):
    job = submit(client, photo, {"steps": 100}).json()["job_id"]
    time.sleep(0.4)
    assert client.post(f"/api/jobs/{job}/cancel").status_code == 200
    last = read_events(client, job)[-1]
    assert last["stage"] == "error" and last["code"] == "cancelled"


def test_queue_runs_one_at_a_time(client, photo):
    first = submit(client, photo, {"steps": 30}).json()["job_id"]
    second = submit(client, photo, {"steps": 10}).json()["job_id"]
    first_events = client.get(f"/api/jobs/{second}/events")  # blocks until second is finished
    assert first_events.status_code == 200
    ev = [json.loads(l[6:]) for l in first_events.text.splitlines() if l.startswith("data: ")]
    assert ev[-1]["stage"] == "done"
    # the first one cannot be still running after the second finished
    assert read_events(client, first)[-1]["stage"] == "done"


def test_cancel_queued_job(client, photo):
    submit(client, photo, {"steps": 30})
    queued = submit(client, photo, {"steps": 10}).json()["job_id"]
    client.post(f"/api/jobs/{queued}/cancel")
    last = read_events(client, queued)[-1]
    assert last["stage"] == "error" and last["code"] == "cancelled"


@pytest.mark.parametrize(
    "settings, field",
    [
        ({"steps": 5}, "steps"),
        ({"steps": 101}, "steps"),
        ({"steps": 12.5}, "steps"),
        ({"guidance": 0.5}, "guidance"),
        ({"guidance": 11}, "guidance"),
        ({"octree_resolution": 300}, "octree_resolution"),
        ({"max_faces": 10}, "max_faces"),
        ({"target_mm": -1}, "target_mm"),
        ({"seed": -2}, "seed"),
        ({"mode": "triple"}, "mode"),
        ({"remove_bg": "yes"}, "remove_bg"),
        ({"bogus": 1}, "bogus"),
    ],
)
def test_settings_validation(client, photo, settings, field):
    r = submit(client, photo, settings)
    assert r.status_code == 422
    d = r.json()["detail"]
    assert d["field"] == field and d["message"] and d["code"]


def test_settings_not_json(client, photo):
    r = client.post("/api/jobs", files={"front": ("a.png", photo, "image/png")}, data={"settings": "{nope"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "bad_settings"


def test_front_required(client):
    r = client.post("/api/jobs", data={"settings": "{}"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "front_missing"


def test_bad_file_type(client):
    r = submit(client, b"", files={"front": ("a.txt", b"hello, not an image", "text/plain")})
    assert r.status_code == 415 and r.json()["detail"]["code"] == "bad_format"


def test_gif_is_rejected(client):
    r = submit(client, b"", files={"front": ("a.gif", png_bytes(fmt="GIF"), "image/gif")})
    assert r.status_code == 415


def test_empty_file(client):
    r = submit(client, b"", files={"front": ("a.png", b"", "image/png")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "empty_file"


def test_too_small(client):
    r = submit(client, b"", files={"front": ("a.png", png_bytes((20, 20)), "image/png")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "too_small"


def test_too_large(client, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)  # anything is "too large"
    r = submit(client, png_bytes())
    assert r.status_code == 413 and r.json()["detail"]["code"] == "file_too_large"


def test_unknown_job(client):
    assert client.get("/api/jobs/nope/events").status_code == 404
    assert client.get("/api/jobs/nope/files/model.stl").status_code == 404
    assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_file_name_whitelist(client, photo):
    job = submit(client, photo, {"steps": 10}).json()["job_id"]
    read_events(client, job)
    assert client.get(f"/api/jobs/{job}/files/..%2F..%2Fetc%2Fpasswd").status_code == 404
    assert client.get(f"/api/jobs/{job}/files/model.txt").status_code == 404


def test_foreign_host_is_blocked(client):
    r = client.get("/api/health", headers={"host": "evil.example.com"})
    assert r.status_code == 403


def test_frontend_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Photo2Print" in r.text
    assert client.get("/i18n/pl.json").status_code == 200
