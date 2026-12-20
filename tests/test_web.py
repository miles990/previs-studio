from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from previs_studio.serve import create_app
from tests.conftest import MINI_PROJECT, write_project


def test_web_ui_and_api(tmp_path: Path):
    project = write_project(tmp_path / "web", MINI_PROJECT)
    client = TestClient(create_app(project))

    home = client.get("/")
    assert home.status_code == 200
    assert "previs-studio" in home.text
    assert "project.yaml" in home.text
    script = client.get("/static/app.js")
    assert script.status_code == 200
    assert "innerHTML" not in script.text
    assert "textContent" in script.text

    manifest = client.get("/api/manifest")
    assert manifest.status_code == 200
    assert manifest.json()["schema_version"] == "1.0"

    loaded = client.get("/api/project")
    assert loaded.status_code == 200
    yaml_text = loaded.json()["yaml"]
    assert "mini-previs" in yaml_text

    valid = client.post("/api/validate", json={"yaml": yaml_text})
    assert valid.status_code == 200
    assert valid.json()["ok"] is True

    bad = client.post("/api/validate", json={"yaml": "schema_version: '1.0'\n"})
    assert bad.status_code == 422
    assert bad.headers["content-type"].startswith("application/problem+json")
    problem = bad.json()
    assert problem["type"].endswith("/validation-error")

    saved = client.put("/api/project", json={"yaml": yaml_text})
    assert saved.status_code == 200

    previs = client.post("/api/previs")
    assert previs.status_code == 200
    assert previs.json()["frame_count"] == 16

    pack = client.post("/api/pack")
    assert pack.status_code == 200
    assert pack.json()["costs"]["providers"]

    post = client.post("/api/post")
    assert post.status_code == 200
    assert post.json()["ops"]

    status = client.get("/api/status")
    assert status.json()["previs_mp4"] is True
    assert status.json()["post_mp4"] is True

    media = client.get("/media/previs.mp4")
    assert media.status_code == 200
    assert media.headers["content-type"].startswith("video/")
