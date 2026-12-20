import numpy as np

from previs_studio.post import _transform


def test_protected_overlaps_count_once_across_frames():
    plate = np.full((40, 100, 3), (255, 150, 24), np.uint8)
    op = dict(type="recolor_mask", id="cool", hsv_low=[0, 100, 100],
              hsv_high=[25, 255, 255], target_hsv=[108, 245, 255],
              exclude=[[0.1, 0.1, 0.2, 0.5], [0.2, 0.1, 0.2, 0.5]])
    report = {}
    for frame in _transform(iter([plate]*3), op, 24, report):
        assert np.array_equal(plate[4:24,10:40], frame[4:24,10:40])
        assert frame[10,41,2] == 255
    assert report["protected_pixels"] == 3*30*20


def test_portal_aperture_opens_rotates_and_tracks():
    from previs_studio.post import op_tracked_overlay

    plate = np.full((180, 320, 3), 90, np.uint8)
    op = dict(id="gate", mode="keyframed", type="tracked_overlay",
              roi=[0.1,0.1,0.4,0.8], overlay="portal", radius=100)
    first, opened, later = [op_tracked_overlay([plate], op, offset=i)[0][0] for i in (0,24,36)]
    assert np.count_nonzero(first != plate) < np.count_nonzero(opened != plate)/4
    assert not np.array_equal(opened, later)
    assert opened[90,96,0] < 20 and opened[:,:,2].max() == 255
    assert np.array_equal(opened[:,:32], plate[:,:32])
    assert np.array_equal(opened[:,160:], plate[:,160:])
    plate[18:162,32:160] = np.random.default_rng(2).integers(0,255,(144,128,3))
    op["mode"] = "template"
    output, detail = op_tracked_overlay([plate, np.roll(plate, 50, axis=1)], op, offset=24)
    assert detail["centers"][-1]["x"] == 146
    assert output[-1][90,146,0] < 20


def test_beams_stagger_and_keep_original_edit():
    from previs_studio.post import op_extend_shot

    plate = np.zeros((180, 320, 3), np.uint8)
    op = dict(id="lights", seconds=2, mode="hold", overlay="beams",
              origins=[[0.25,0.8],[0.75,0.8]])
    output, detail = op_extend_shot([plate], op, fps=12)
    assert len(output) == 25 and not output[0].any()
    assert output[6][80,80,2] == 255 and output[6][80,240,2] == 0
    assert output[-1][80,240,2] == 255 and not plate.any()
    assert detail["added_frames"] == 24
