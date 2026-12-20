from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from previs_studio.post import apply_post_ops, op_recolor_mask
from previs_studio.previs import render_previs
from tests.conftest import MINI_PROJECT, write_project


def test_all_four_ops_and_spill_pass(mini_project: Path):
    out = mini_project.parent / "output"
    render_previs(mini_project, out)
    report = apply_post_ops(mini_project, out)
    assert Path(report["mp4"]).is_file()
    types = [op["type"] for op in report["ops"]]
    assert types == ["recolor_mask", "patch_text", "tracked_overlay", "extend_shot"]
    recolor = report["ops"][0]
    assert "changed_pixel_ratio" in recolor
    assert recolor["spill_warning"] is False
    assert recolor["self_check"] == "pass"
    assert report["ops"][1]["text"] == "SATCOM-7"
    assert report["ops"][1]["patched_pixel_ratio"] > 0
    assert report["ops"][2]["track_mode"] == "keyframed"
    assert report["ops"][3]["added_frames"] >= 1
    assert report["self_check"] == "pass"
    assert (out / "post_report.json").is_file()
    # Tail extension should lengthen the movie versus previs.
    assert report["frame_count"] > 16


def test_spill_warning_triggers_on_wide_mask(tmp_path: Path):
    data = yaml.safe_load(yaml.safe_dump(MINI_PROJECT))
    data["post"]["ops"] = [
        {
            "id": "recolor-sky",
            "type": "recolor_mask",
            "shot": "S01",
            "hsv_low": [0, 0, 0],
            "hsv_high": [179, 255, 255],
            "target_hsv": [120, 200, 200],
            "max_area_ratio": 0.05,
            "preserve_value": False,
        }
    ]
    project = write_project(tmp_path / "spill", data)
    out = project.parent / "output"
    render_previs(project, out)
    report = apply_post_ops(project, out)
    recolor = report["ops"][0]
    assert recolor["changed_pixel_ratio"] > 0.05
    assert recolor["spill_warning"] is True
    assert report["self_check"] == "warn"


def test_recolor_unit_pass_on_tiny_region():
    frame = np.zeros((40, 40, 3), dtype=np.uint8)
    frame[:, :] = (20, 30, 80)
    frame[18:22, 18:22] = (0, 229, 255)
    frames = [frame.copy() for _ in range(3)]
    _, report = op_recolor_mask(
        frames,
        {
            "id": "unit",
            "type": "recolor_mask",
            "hsv_low": [80, 80, 80],
            "hsv_high": [100, 255, 255],
            "target_hsv": [18, 200, 255],
            "max_area_ratio": 0.2,
        },
    )
    assert report["spill_warning"] is False
    assert 0 < report["changed_pixel_ratio"] < 0.2
