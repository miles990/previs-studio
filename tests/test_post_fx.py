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
