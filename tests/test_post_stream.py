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
