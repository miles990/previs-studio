from copy import deepcopy
from pathlib import Path

import numpy as np
import yaml

from previs_studio.stage import contact, render


def test_array_action_and_crane():
    path = Path(__file__).parents[1] / "src/previs_studio/templates/array.yaml"
    project = yaml.safe_load(path.read_text())
    assert project["output"]["height"] == 540
    assert render(project, project["shots"][0], 0).size == (960,540)
    project["output"].update(width=400, height=225)
    assert sum(s["duration"] for s in project["shots"]) == 15
    repair, crane = project["shots"][2:]
    assert contact(repair) == repair["beats"][1]["t"]

    def still(shot, t):
        return np.asarray(render(project, shot, t)).astype(int)

    for shot in project["shots"]:
        sample = shot["duration"] / 2
        plain = deepcopy(shot)
        del plain["stage"]["array"]
        assert np.abs(still(shot, sample) - still(plain, sample)).mean() > 10

    ground = still(crane, 0)
    aerial = still(crane, 4.9)
    assert np.abs(ground - aerial).mean() > 30

    # Number of image cells hit by an active teal lamp increases as
    # activation travels outward. Measuring area alone favours near lights.
    def lit_cells(frame):
        lights = (frame[:, :, 1] - frame[:, :, 0] > 60) & (frame[:, :, 2] > 150)
        return lights.reshape(9, 25, 16, 25).any(axis=(1, 3)).sum()

    assert lit_cells(aerial) > 5 * lit_cells(ground)
