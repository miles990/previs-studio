from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from previs_studio.errors import PrevisError
from previs_studio.schema import validate_project, validate_yaml_text
from tests.conftest import MINI_PROJECT, write_project

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "satellite-robot" / "project.yaml"


def test_example_project_validates():
    report = validate_project(EXAMPLE)
    assert report["ok"] is True
    assert report["schema_version"] == "1.0"
    assert report["shot_count"] == 4
    assert report["post_ops"] == 4


def test_mini_project_validates(mini_project: Path):
    report = validate_project(mini_project)
    assert report["project_id"] == "mini-previs"
    assert report["duration_seconds"] == 2.0


def test_rejects_unknown_camera_move(tmp_path: Path):
    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["shots"][0]["camera"]["move"] = "dolly-zoom"
    path = write_project(tmp_path, data)
    with pytest.raises(PrevisError) as exc:
        validate_project(path)
    problem = exc.value.to_problem()
    assert problem["status"] == 422
    assert problem["type"].endswith("/validation-error")
    assert problem["errors"]


def test_rejects_beat_past_duration():
    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["shots"][0]["beats"].append({"t": 9.0, "label": "Too late"})
    with pytest.raises(PrevisError) as exc:
        validate_yaml_text(yaml.safe_dump(data))
    assert any("exceeds duration" in e["message"] for e in exc.value.extra["errors"])


def test_missing_file():
    with pytest.raises(PrevisError) as exc:
        validate_project("no-such-project.yaml")
    assert exc.value.status == 404
    assert "type" in exc.value.to_problem()
