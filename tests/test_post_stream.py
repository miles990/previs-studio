from copy import deepcopy
from pathlib import Path
import subprocess

import numpy as np
import pytest

from previs_studio.errors import PrevisError
from previs_studio.post import apply_post_ops
from tests.conftest import MINI_PROJECT, write_project


def test_extend_middle_inserts_silence_and_preserves_later_source(tmp_path):
    source = tmp_path / "take.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=blue:s=160x160:r=4:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
    )
    project = deepcopy(MINI_PROJECT)
    project["post"] = dict(
        source=source.name,
        ops=[
            dict(id="pause", shot="S01", type="extend_shot", mode="hold", seconds=0.5)
        ],
    )
    report = apply_post_ops(write_project(tmp_path, project))
    assert report["audio"] and report["frame_count"] == 20
    decoded = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            report["mp4"],
            "-map",
            "0:a",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "s16le",
            "-",
        ]
    )
    samples = np.frombuffer(decoded, dtype=np.int16)
    assert np.std(samples[800:7200]) > 1000
    assert np.std(samples[8800:11200]) < 5
    assert np.std(samples[12800:19200]) > 1000
    assert report["probe"]["width"] == 320
    # Missing footage fails before publishing a new report or replacing the movie.
    before = Path(report["mp4"]).read_bytes()
    project["shots"][0]["duration"] = 3
    with pytest.raises(PrevisError):
        apply_post_ops(write_project(tmp_path, project))
    assert Path(report["mp4"]).read_bytes() == before


def test_tracker_skips_occlusion_and_duplicate_then_resumes():
    from previs_studio.post import _transform

    patch = np.random.default_rng(4).integers(0, 255, (20, 20, 3), dtype=np.uint8)
    first = np.zeros((80, 100, 3), np.uint8)
    first[20:40, 10:30] = patch
    lost = np.zeros_like(first)
    later = np.roll(first, 50, axis=1)
    duplicate = first + later
    op = dict(
        type="patch_text",
        id="t",
        roi=[0.1, 0.25, 0.2, 0.25],
        track=True,
        text="AB",
        inpaint=False,
    )
    report = {}
    changed = list(_transform(iter([first, lost, duplicate, later]), op, 24, report))
    assert np.array_equal(changed[1], lost)
    assert np.array_equal(changed[2], duplicate)
    assert not np.array_equal(changed[3], later)
    assert np.array_equal(changed[3][:, :60], later[:, :60])
    assert report["skipped_frames"] == 2
    assert report["self_check"] == "warn"


def test_miss_does_not_change_unselected_pixels():
    from previs_studio.post import op_recolor_mask

    frame = np.random.default_rng(1).integers(0, 255, (40, 60, 3), dtype=np.uint8)
    op = dict(
        id="target",
        hsv_low=[80, 80, 80],
        hsv_high=[100, 255, 255],
        target_hsv=[20, 255, 255],
        roi=[0, 0, 0.5, 1],
    )
    frame[:, :30] = [35, 35, 35]
    out, detail = op_recolor_mask([frame], op)
    assert detail["content_check"] == "warn"
    assert np.array_equal(out[0], frame)
    frame[10:20, 10:20] = [0, 255, 255]
    out, detail = op_recolor_mask([frame], op)
    assert detail["changed_pixel_ratio"] > 0
    assert np.array_equal(out[0][:, 30:], frame[:, 30:])


def test_review_sheet_is_pre_encode_and_shot_local(mini_project):
    from PIL import Image

    data = deepcopy(MINI_PROJECT)
    data["post"]["ops"] = [data["post"]["ops"][1]]
    report = apply_post_ops(write_project(mini_project.parent, data))
    assert report["visual_review"] == "required"
    before, after, diff = np.hsplit(
        np.asarray(Image.open(report["shots"][0]["comparison"])), 3
    )
    assert np.any(diff)
    expected = np.abs(after.astype(int) - before) * 4
    assert np.array_equal(np.minimum(expected, 255), diff)
    assert not np.any(np.asarray(Image.open(report["shots"][1]["comparison"]))[:, 640:])


def test_perspective_sign_protects_corners():
    from previs_studio.post import op_patch_text
    frame = np.zeros((100, 200, 3), np.uint8)
    out, report = op_patch_text([frame], dict(
        id="sign", text="SAT-7", roi=[0, 0, 1, 1], inpaint=False,
        quad=[[0.25, 0.2], [0.8, 0], [1, 0.95], [0, 0.75]]))
    assert report["fits"]
    assert out[0][50, 100].any()
    assert not out[0][:10, :30].any()


def test_zoom_patch_stays_inside_sign():
    from pathlib import Path
    from previs_studio.project import load_project
    from previs_studio.post import _transform
    data = load_project(Path(__file__).parents[1]/"examples/satellite-robot/project.yaml")
    op = data["post"]["ops"][1]
    plate = np.zeros((540, 960, 3), np.uint8)
    for i, result in enumerate(_transform(iter([plate]*60), op, 24, {}, 2.5)):
        u = i / 60
        scale = 70 * 1.2 * (0.72 + 0.45 * 0.70) * (1 + 0.18*u*u*(3-2*u))
        y, x = np.where(result.any(axis=2))
        assert abs(x-652.8).max() < 0.7*scale-3
        assert y.min() > 378-1.25*scale+3 and y.max() < 378-0.7*scale-3
