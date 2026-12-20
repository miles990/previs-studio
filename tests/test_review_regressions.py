from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from previs_studio.cli import main
from previs_studio.errors import PrevisError
from previs_studio.ffmpeg_util import encode_rgb_frames, probe_video
from previs_studio.pack import build_production_pack
from previs_studio.paths import contained_path, require_safe_shot_id
from previs_studio.post import apply_post_ops, op_patch_text, op_tracked_overlay, resample_frames
from previs_studio.previs import render_frame, render_previs
from previs_studio.project import load_project
from previs_studio.schema import validate_project, validate_yaml_text
from previs_studio.serve import create_app
from tests.conftest import MINI_PROJECT, write_project

WEB_JS = Path(__file__).resolve().parents[1] / "src" / "previs_studio" / "web" / "app.js"


def test_rejects_unsafe_shot_ids_and_path_escape(tmp_path: Path):
    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["shots"][0]["id"] = "/tmp/victim"
    path = write_project(tmp_path / "unsafe", data)
    with pytest.raises(PrevisError) as exc:
        validate_project(path)
    assert exc.value.status == 422
    assert any(
        "does not match" in e["message"] or "pattern" in e["message"] or "Unsafe" in e["message"]
        for e in exc.value.extra["errors"]
    )

    data["shots"][0]["id"] = "../escape"
    path = write_project(tmp_path / "dotdot", data)
    with pytest.raises(PrevisError):
        validate_project(path)

    with pytest.raises(PrevisError):
        require_safe_shot_id("foo/bar")
    with pytest.raises(PrevisError):
        contained_path(tmp_path / "out", "..", "outside.txt")


def test_web_ui_does_not_use_innerhtml_for_project_strings():
    source = WEB_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in source
    assert "textContent" in source
    assert "appendCell" in source


def test_malformed_structure_returns_validation_not_crash(tmp_path: Path, capsys):
    with pytest.raises(PrevisError) as exc:
        validate_yaml_text(
            yaml.safe_dump(
                {
                    "schema_version": "1.0",
                    "project": {"id": "broken", "title": "Broken"},
                    "output": {"width": 320, "height": 180, "fps": 8},
                    "shots": [None],
                }
            )
        )
    assert exc.value.status == 422
    assert exc.value.extra["errors"]

    bad = tmp_path / "project.yaml"
    bad.write_text(
        "schema_version: '1.0'\nproject: {id: broken, title: Broken}\n"
        "output: {width: 320, height: 180, fps: 8}\nshots:\n  - id: S01\n    duration: abc\n",
        encoding="utf-8",
    )
    code = main(["validate", str(bad), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code != 0
    assert payload["status"] == 422
    assert payload["errors"]

    client = TestClient(create_app(bad))
    response = client.post("/api/validate", json={"yaml": bad.read_text(encoding="utf-8")})
    assert response.status_code == 422
    assert response.json()["type"].endswith("/validation-error")


def test_pack_invalidates_stale_previs_cache(mini_project: Path):
    out = mini_project.parent / "output"
    first = render_previs(mini_project, out)
    first_fp = first["fingerprint"]
    pack_a = build_production_pack(mini_project, out)
    assert Path(pack_a["production_pack"]).is_file()

    data = load_project(mini_project)
    data["shots"][0]["duration"] = 1.5
    data["shots"][0]["actors"][0]["keyframes"][-1]["t"] = 1.5
    write_project(mini_project.parent, data)
    pack_b = build_production_pack(mini_project, out)
    report = json.loads((out / "previs_report.json").read_text(encoding="utf-8"))
    assert report["fingerprint"] != first_fp
    assert report["frame_count"] != first["frame_count"]
    assert pack_b["ok"] is True
    probe = probe_video(out / "previs.mp4")
    assert probe["duration"] == pytest.approx(2.5, abs=0.15)


def test_post_resamples_source_fps_before_shot_split(tmp_path: Path):
    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["output"]["fps"] = 8
    data["post"]["ops"] = []
    project = write_project(tmp_path / "fps", data)
    out = project.parent / "output"
    out.mkdir(parents=True, exist_ok=True)
    frames = [np.full((180, 320, 3), (i * 20) % 255, dtype=np.uint8) for i in range(8)]
    source = out / "source_4fps.mp4"
    encode_rgb_frames(frames, source, width=320, height=180, fps=4)
    data["post"]["source"] = str(source)
    write_project(project.parent, data)
    report = apply_post_ops(project, out)
    assert report["source_fps"] == pytest.approx(4.0, abs=0.2)
    assert report["fps"] == 8
    # 8 source frames at 4 fps = 2.0s → 16 frames at 8 fps
    assert report["frame_count"] == 16
    probe = probe_video(report["mp4"])
    assert probe["duration"] == pytest.approx(2.0, abs=0.2)


def test_resample_frames_unit():
    frames = [np.zeros((2, 2, 3), dtype=np.uint8) + i for i in range(4)]
    out = resample_frames(frames, 4, 8)
    assert len(out) == 8


def test_previs_streams_without_requiring_full_timeline_buffer(mini_project: Path):
    source = Path(__file__).resolve().parents[1] / "src" / "previs_studio" / "previs.py"
    text = source.read_text(encoding="utf-8")
    assert "frames.append(frame)" not in text
    assert "shot_frames[meta[\"shot\"]].append(frame)" not in text
    report = render_previs(mini_project, mini_project.parent / "output")
    assert report["frame_count"] == 16
    assert Path(report["mp4"]).is_file()
    assert report["fingerprint"]


def test_patch_text_ratio_is_not_divided_by_frame_count_twice():
    frames = [np.zeros((40, 40, 3), dtype=np.uint8) for _ in range(4)]
    _, report = op_patch_text(
        frames,
        {
            "id": "patch",
            "type": "patch_text",
            "roi": [0.25, 0.25, 0.5, 0.5],
            "text": "OK",
            "fill": "#112233",
            "color": "#FFFFFF",
            "font_size": 12,
            "inpaint": False,
        },
    )
    assert report["patched_pixel_ratio"] > 0.9


def test_keyframed_opacity_hides_entity(mini_project: Path):
    project = load_project(mini_project)
    shot = project["shots"][0]
    visible = render_frame(project, shot, 0.0, global_time=0.0, hud=False)
    shot["actors"][0]["keyframes"] = [
        {"t": 0.0, "x": 0.25, "y": 0.74, "scale": 1.0, "opacity": 0.0},
        {"t": 1.0, "x": 0.40, "y": 0.72, "scale": 1.05, "opacity": 0.0},
    ]
    hidden = render_frame(project, shot, 0.0, global_time=0.0, hud=False)
    vis = np.asarray(visible)
    hid = np.asarray(hidden)
    # Actor sits near x=0.25, y=0.74 on a 320x180 canvas.
    region_vis = vis[110:160, 50:110]
    region_hid = hid[110:160, 50:110]
    assert np.abs(region_vis.astype(np.int16) - region_hid.astype(np.int16)).sum() > 500


def test_template_track_warning_propagates_to_overall_self_check(tmp_path: Path):
    rng = np.random.default_rng(11)
    first = rng.integers(0, 255, size=(90, 160, 3), dtype=np.uint8)
    first[22:52, 40:70] = rng.integers(0, 255, size=(30, 30, 3), dtype=np.uint8)
    later = np.full((90, 160, 3), 18, dtype=np.uint8)
    _, unit = op_tracked_overlay(
        [first, later, later],
        {
            "id": "track",
            "type": "tracked_overlay",
            "mode": "template",
            "roi": [0.25, 0.244, 0.188, 0.333],
            "overlay": "ring",
        },
        fps=8,
    )
    assert unit["mean_confidence"] < 0.35
    assert unit["self_check"] == "warn"

    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["output"] = {"width": 160, "height": 90, "fps": 8, "director_hud": False}
    data["shots"] = [
        {
            "id": "S01",
            "title": "Track",
            "duration": 1.0,
            "camera": {"move": "static"},
            "beats": [{"t": 0.0, "label": "Hold"}],
        }
    ]
    data["post"] = {
        "source": "placeholder",
        "ops": [
            {
                "id": "track-fail",
                "type": "tracked_overlay",
                "shot": "S01",
                "mode": "template",
                "roi": [0.25, 0.244, 0.188, 0.333],
                "overlay": "crosshair",
            }
        ],
    }
    project = write_project(tmp_path / "track", data)
    out = project.parent / "output"
    out.mkdir(parents=True, exist_ok=True)
    source = out / "track_src.mp4"
    encode_rgb_frames([first, first] + [later] * 6, source, width=160, height=90, fps=8)
    data["post"]["source"] = str(source)
    write_project(project.parent, data)
    report = apply_post_ops(project, out)
    assert report["ops"][0]["self_check"] == "warn"
    assert report["self_check"] == "warn"
    assert report["op_warnings"]
    assert report["spill_warnings"] == []
