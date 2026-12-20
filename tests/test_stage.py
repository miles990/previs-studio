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


def test_prop_and_focus():
    import base64, struct, json, pytest
    from previs_studio.stage import mesh

    doc = {
        "buffers": [{"byteLength": 36}],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "accessors": [
            {"bufferView": 0, "count": 3, "type": "VEC3", "componentType": 5126}
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
    }

    def encode():
        data = json.dumps(doc).encode()
        data += b" " * (-len(data) % 4)
        raw = (
            struct.pack("<4sIII4s", b"glTF", 2, 64 + len(data), len(data), b"JSON")
            + data
            + struct.pack("<I4s9f", 36, b"BIN\0", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        )
        return base64.b64encode(raw).decode()

    p = {"output": {"width": 480, "height": 270}}
    s = {"duration": 5, "stage": {"action": "hold"}}
    initial = render(p, s, 1).tobytes()
    p["assets"] = {"model": encode()}
    with_prop = render(p, s, 1).tobytes()
    assert initial != with_prop
    s["stage"]["focus"] = 0.8
    assert with_prop != render(p, s, 1).tobytes()
    doc["accessors"][0]["count"] = 999999
    with pytest.raises(ValueError):
        mesh(encode())
    with pytest.raises(ValueError):
        mesh("x" * 4194305)


def test_mix_crosses_block_without_moving_other_shots():
    import base64
    track = dict(start=0.9, gain=0.5, label="dialogue",
                 pcm=base64.b64encode(np.full(RATE, 2000, dtype="<i2")).decode())
    project = {"output":{"fps":24}, "shots":[{"duration":1.5,"audio":[track]}, {"duration":1}]}
    signal = np.frombuffer(b"".join(score(project)), dtype="<i2")
    assert not signal[:21600].any() and not signal[36000:].any()
    assert np.all(signal[21600:36000] == 999)
