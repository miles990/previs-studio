from __future__ import annotations

from pathlib import Path

from previs_studio.ffmpeg_util import probe_video
from previs_studio.previs import render_previs


def test_previs_writes_mp4_and_keyframes(mini_project: Path):
    out = mini_project.parent / "output"
    report = render_previs(mini_project, out)
    mp4 = Path(report["mp4"])
    assert mp4.is_file()
    assert mp4.stat().st_size > 1000
    probe = probe_video(mp4)
    assert probe["codec"] == "h264"
    assert probe["width"] == 320
    assert probe["height"] == 180
    assert report["frame_count"] == 16
    assert report["keyframes"]
    for item in report["keyframes"]:
        path = Path(item["path"])
        assert path.is_file()
        assert path.suffix == ".png"
        assert path.stat().st_size > 100
    assert (out / "shots" / "S01.mp4").is_file()
    assert (out / "previs_report.json").is_file()


def test_incremental_previs(mini_project):
    from tests.conftest import write_project
    from previs_studio.project import load_project
    first = render_previs(mini_project)
    data = load_project(mini_project)
    data["shots"][0]["title"] = "New shot"
    write_project(mini_project.parent, data)
    assert render_previs(mini_project)["reused"] == ["S02"]
    Path(first["shots"][1]["mp4"]).write_bytes(b"incomplete")
    assert render_previs(mini_project)["reused"] == ["S01"]


def test_direct_post_refresh_and_still_recovery(mini_project):
    import json
    from tests.conftest import write_project
    from previs_studio.project import load_project
    from previs_studio.post import apply_post_ops
    from previs_studio.pack import build_production_pack
    first = render_previs(mini_project)
    project = load_project(mini_project)
    project["output"]["director_hud"] = not project["output"].get("director_hud", True)
    write_project(mini_project.parent, project)
    apply_post_ops(mini_project)
    latest = json.loads((mini_project.parent/"output/previs_report.json").read_text())
    assert first["digest"] != latest["digest"]
    still = Path(latest["keyframes"][0]["path"])
    still.write_bytes(b"broken")
    build_production_pack(mini_project)
    assert still.read_bytes().startswith(b"\x89PNG")
