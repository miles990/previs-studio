import numpy as np
from previs_studio.stage import contact, render
from previs_studio.sound import score, RATE


def test_cuts_and_contact():
    shot = {"stage": {"action": "repair"}, "duration": 6}
    project = {"output": {"width": 480, "height": 270, "fps": 24}, "shots": [shot]}

    def frame():
        return np.asarray(render(project, shot, 3.2))

    live = frame()
    assert contact(shot) == 3.2
    assert live[129, 306, 1] > 200
    samples = np.frombuffer(b"".join(score(project)), dtype="<i2")
    assert len(samples) == RATE * 6
    assert np.std(samples[int(RATE * 3.2) : int(RATE * 3.3)]) > 2 * np.std(
        samples[0:2400]
    )
    shot["stage"]["pause"] = 1
    assert frame()[129, 306, 1] < 120
    cuts = []
    for cut in ("warm", "lonely", "tense"):
        shot["stage"]["cut"] = cut
        cuts.append(frame().tobytes())
    assert len(set(cuts)) == 3
