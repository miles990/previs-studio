from fastapi.testclient import TestClient
from previs_studio.serve import create_app


def test_propose(tmp_path):
    client = TestClient(create_app(tmp_path / "project.yaml"))
    project = client.get("/api/relay").json()
    body = dict(project=project, index=2, t=3.3)
    before = client.post("/api/frame", json=body)
    assert before.content.startswith(b"\xff\xd8")
    proposal = client.post("/api/direct", json=dict(body, text="孤獨，猶豫1秒")).json()
    shots = proposal["project"]["shots"]
    assert shots[2]["stage"]["pause"] == 1
    assert shots[:2]+shots[3:] == project["shots"][:2]+project["shots"][3:]
    assert before.content != client.post("/api/frame", json=dict(body, project=proposal["project"])).content
    assert client.post("/api/direct", json=dict(body, text="xxyy")).status_code == 422
    assert not (tmp_path / "project.yaml").exists()


def test_history_and_import(mini_project):
    from previs_studio.previs import render_previs
    from pathlib import Path
    client = TestClient(create_app(mini_project))
    old = mini_project.read_text()
    relay = client.get("/api/relay").json()
    yaml = client.post("/api/dump", json={"project": relay}).json()
    movie = Path(render_previs(mini_project)["mp4"])
    imported = client.post("/api/import", files={"file": ("clip.mp4", movie.read_bytes())})
    relay["post"] = {"source": imported.json()["source"], "ops": []}
    assert client.post("/api/frame", json={"project": relay, "repair": True}).content.startswith(b"\xff\xd8")
    assert client.put("/api/project", json=yaml).is_success
    assert client.get("/api/history").json()["versions"][0]["yaml"] == old


def test_local_model_is_bounded_and_camera_lock_wins(monkeypatch):
    from previs_studio.local_direction import grammar
    import pytest
    import subprocess
    from types import SimpleNamespace
    monkeypatch.setenv("PREVIS_LOCAL_CLI", "/trusted/local")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(
        stdout='{"cut":"tense","pause":1.1,"yaw":12}'))
    client = TestClient(create_app())
    data = client.get("/api/relay").json()
    proposal = client.post("/api/direct", json=dict(
        index=2, project=data, text="ai: 讓它有點害怕，保持鏡位完全不動")).json()
    assert proposal["fields"] == ["pause"]
    for invalid in ({"lens": -1}, {"path":"new"}, {"yaw":True}, {"pause":float("nan")}):
        with pytest.raises(ValueError):
            grammar(invalid, {})
