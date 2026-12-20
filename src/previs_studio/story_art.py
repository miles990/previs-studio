"""Paper skies. A time-addressable illustrated miniature theatre."""

from math import sin, cos, pi
from random import Random
import cv2
import numpy as np
from PIL import Image, ImageColor


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def render(project, shot, t):
    s = shot["story"]
    place, mood, action, hero, goal = (
        s[k] for k in ("place", "mood", "action", "hero", "subject")
    )
    u = t / shot["duration"]
    h, w = (project["output"][k] for k in ("height", "width"))
    unit = min(w / 960, h / 540)
    # Dolly in to the search. Pull out to show the object of discovery.
    push = {
        "enter": -0.04 * ease(u),
        "search": 0.20 * ease(u),
        "discover": 0.20 * (1 - ease(1.6 * u)),
        "celebrate": 0.035 * ease(u),
        "rest": 0.035 - 0.14 * ease(u),
    }[action]
    push = {"push": .2*ease(u), "pull": .2*(1-ease(u)), "locked": 0}.get(s.get("camera"),push)
    rng = Random(61)
    sky, low, hill, dark = {
        "lonely": ((9, 13, 47), (126, 158, 215), (62, 85, 145), (18, 26, 68)),
        "tense": ((33, 13, 55), (255, 102, 68), (129, 46, 74), (40, 19, 53)),
        "warm": ((34, 31, 89), (255, 185, 119), (172, 93, 109), (55, 33, 75)),
    }[mood]
    cream, gold, ink = (255, 243, 207), (255, 194, 86), (25, 21, 52)
    im = np.empty((h, w, 3), np.uint8)
    im[:] = np.linspace(sky, low, h)[:, None, :]
    z = unit
    ox, oy = w / 2 - 480 * z, h / 2 - 270 * z

    def pt(x, y):
        return round(ox + x * z), round(oy + y * z)

    def oval(x, y, a, b, c, angle=0):
        cv2.ellipse(
            im,
            pt(x, y),
            (max(1, round(z * a)), max(1, round(z * b))),
            angle,
            0,
            360,
            c,
            -1,
            cv2.LINE_AA,
        )

    def poly(points, c):
        cv2.fillPoly(im, [np.int32([pt(*p) for p in points])], c, cv2.LINE_AA)

    def line(x, y, X, Y, r, c):
        cv2.line(im, pt(x, y), pt(X, Y), c, max(1, round(z * r)), cv2.LINE_AA)

    def glow(x, y, r, c):
        X, Y = pt(x, y)
        R = max(1, int(r * z))
        a, b = max(0, X - R), max(0, Y - R)
        d, e = min(w, X + R), min(h, Y + R)
        if d <= a or e <= b:
            return
        j, i = np.ogrid[b:e, a:d]
        f = np.maximum(0, 1 - ((i - X) ** 2 + (j - Y) ** 2) / R**2) ** 3
        im[b:e, a:d] = np.minimum(255, im[b:e, a:d] + f[:, :, None] * c)

    def star(x, y, r, c):
        poly(
            [
                (
                    x + r * cos(i * pi / 4) * (1 if i % 2 == 0 else 0.23),
                    y + r * sin(i * pi / 4) * (1 if i % 2 == 0 else 0.23),
                )
                for i in range(8)
            ],
            c,
        )

    for i in range(225):
        x, y = rng.uniform(-450, 1410), rng.uniform(-500, 400)
        star(x - 10 * u, y, 1.6 + sin(i + t * 2) + (4 if i % 11 == 0 else 0), cream)
    for i in range(2):
        k = (t * 0.24 + i * 0.43) % 1
        if k < 0.18:
            line(
                480 + i * 390 - 900 * k,
                20 + k * 430,
                460 + i * 390 - 900 * k,
                30 + k * 430,
                1,
                gold,
            )
    # A ring of light on the horizon, flecks of drifting snow or sparks.
    glow(635, 365, 350, (34, 24, 20))
    for i in range(75):
        sx = (i * 151 + 21 * t) % 1300 - 170
        sy = (i * 73 + (46 if place == "snow" else -12) * t) % 560 - 15
        oval(
            sx,
            sy,
            1 + i % 3 if place == "snow" else 1,
            1,
            cream if place == "snow" else low,
        )
    z = unit * (1 + push * 0.36)
    ox, oy = w / 2 - 480 * z, h / 2 - 270 * z
    # Horizon silhouettes drift more rapidly at smaller depths.
    for depth, col in enumerate((hill, dark)):
        for i in range(-12, 32):
            x = 54 * i - 18 * u * (depth + 1)
            y = 365 - depth * -32 - rng.random() * 75
            if place == "city":
                poly([(x, y - 55), (x + 52, y - 55), (x + 52, 680), (x, 680)], col)
                for j in range(10):
                    if rng.random() > 0.35:
                        oval(x + 11 + j % 3 * 14, y - 42 + j // 3 * 18, 3, 5, gold)
            elif place == "forest":
                line(x, y - 140, x, 510, 17, col)
                for j in range(3):
                    poly(
                        [
                            (x - 72, y + j * 54),
                            (x, y - 175 + j * 54),
                            (x + 72, y + j * 54),
                        ],
                        col,
                    )
                    line(
                        x,
                        y - 174 + j * 54,
                        x + 72,
                        y + j * 54,
                        2,
                        hill if depth else low,
                    )
            elif place == "sea":
                oval(x, y + 70 + 7 * sin(t + i), 83, 35, col)
            elif place == "desert":
                oval(x, y + 121, 210, 120, col)
            else:
                poly([(x - 103, 470), (x, y), (x + 150, 470)], col)
                if place == "snow":
                    poly(
                        [
                            (x - 20, y + (470 - y) * 0.194),
                            (x, y),
                            (x + 29, y + (470 - y) * 0.194),
                            (x + 7, y + 14),
                        ],
                        cream,
                    )
    if s.get("scenery"):
        from .motif import paint

        img = Image.fromarray(im)
        paint(
            img,
            {**s, "motif": s["scenery"]},
            round(0.52 * w),
            round(0.42 * h),
            round(0.64 * min(w, h)),
            t,
        )
        im = np.array(img)
    z = unit * (1 + push * 0.65)
    ox, oy = w / 2 - 480 * z, h / 2 - 270 * z
    ground = (178, 204, 230) if place == "snow" else hill
    poly(
        [(-940, 414), (240, 388), (740, 405), (2000, 348), (2000, 1500), (-940, 1500)],
        ground,
    )
    for i in range(60):
        x, y = rng.uniform(-300, 1310), rng.uniform(410, 620)
        r = rng.uniform(5, 30)
        if place == "moon":
            oval(x, y, r, r * 0.23, low)
            oval(x, y - 2, r, r * 0.23, dark)
        else:
            line(x, y, x + r, y, 2, low)
    z = unit * (1 + push * 0.45)
    ox, oy = w / 2 - 480 * z, h / 2 - 270 * z
    reveal = (
        ease((u - 0.06) * 2)
        if action == "discover"
        else (0 if action in ("enter", "search") else 1)
    )
    x, y = 695, 152 + 7 * sin(t * 1.4) + 145 * (1 - reveal)
    if action == "search":
        hint = ease(u*2) * (.86+.14*sin(4*t))
        glow(x, y, 62*hint, (18,42,89) if goal=="earth" else (63,41,28))
        oval(x,y,5*hint,5*hint,(118,210,255) if goal=="earth" else gold)
    if reveal:
        glow(x, y, 206 * reveal, (45, 62, 95))
        ox, oy = pt(x, y)
        z *= reveal
        if goal == "earth":
            oval(0, 0, 91, 91, (166, 252, 255))
            oval(0, 0, 87, 87, (42, 150, 210))
            oval(-12, 4, 73, 80, (42, 88, 182))
            poly(
                [
                    (-68, -23),
                    (-43, -59),
                    (-6, -71),
                    (22, -57),
                    (4, -31),
                    (-26, -23),
                    (-17, -5),
                    (-36, 5),
                ],
                (93, 210, 167),
            )
            poly(
                [(-37, 6), (-5, 1), (22, 25), (-3, 43), (-14, 72), (-25, 51)],
                (62, 181, 152),
            )
            poly(
                [
                    (51, -45),
                    (69, -35),
                    (78, -7),
                    (61, 6),
                    (47, 47),
                    (32, 14),
                    (45, -18),
                ],
                (128, 230, 155),
            )
            for j in range(6):
                oval(37 * sin(j * 4 + 0.2 * t), -55 + j * 21, 25, 4, cream, -9)
        elif goal == "star":
            star(0, 0, 87, gold)
            star(0, 0, 56, cream)
        elif goal == "heart":
            for d in [-1, 1]:
                oval(d * 24, -15, 35, 35, (255, 83, 91))
            poly([(-57, -4), (57, -4), (0, 59)], (255, 83, 91))
        elif goal == "flower":
            for j in range(7):
                oval(40 * cos(j * 0.898), 40 * sin(j * 0.898), 25, 25, cream)
            oval(0, 0, 25, 25, gold)
        elif goal == "lantern":
            line(0, 35, 0, 80, 4, gold)
            oval(0, 0, 43, 57, (255, 86, 47))
            oval(0, 0, 27, 53, gold)
            for d in [-1, 1]:
                line(-19, d * 53, 19, d * 53, 9, ink)
        else:
            oval(0, 0, 76, 76, gold)
        glow(16, -15, 76, (53, 50, 23))
        for j in range(11):
            theta = j * 2.4 + 0.14 * t
            rad = 115 + 11 * sin(j * 5)
            star(cos(theta) * rad, sin(theta) * rad, 4 + 3 * sin(t * 4 + j), gold)
        z = unit
        ox, oy = w / 2 - 480 * z, h / 2 - 270 * z
    z = unit * (1 + push)
    ox, oy = w / 2 - 480 * z, h / 2 - 270 * z
    # Local puppet coordinates, origin at planted feet.
    gait = t * 8
    moving = action == "enter"
    x = 322 + 650 * s.get("x", 0) - (215 * (1 - u) if moving else 0)
    jump = 66 * max(0, sin(t * 4)) if action == "celebrate" else 0
    if place == "sea":
        for j in range(27):
            line(
                480 + 166 * sin(j * 73) + 8 * sin(t * 3),
                410 + j * 4,
                535 + 166 * sin(j * 73) + 12 * sin(t * 3),
                410 + j * 4,
                2,
                low,
            )
    oval(x, 414, 108 - jump * 0.5, 12, dark)
    ox, oy = pt(x, 410 - jump)
    z *= s.get("zoom", 1) * (1 if s.get("camera")=="locked" else 0.95 + 0.05 * ease(u))
    coat = ImageColor.getrgb(s.get("color", "#FB773B"))
    shadow = tuple(int(v * 0.7) for v in coat)
    animal = hero in ("fox", "dog", "rabbit", "cat", "custom")
    bob = 4 * sin(2 * t) if not moving else -9 * abs(sin(gait))
    look = 15 * sin(t * 2) if action == "search" else 12 * reveal
    if hero == "custom":
        from .motif import paint

        img = Image.fromarray(im)
        paint(img, s, *pt(0, -126 + bob), round(250 * z), t)
        return img
    if hero == "whale":
        oval(0, -90 + bob, 116, 67, coat)
        oval(9, -57 + bob, 87, 34, cream)
        for d in [-1, 1]:
            oval(-132, -98 + bob + 24 * d, 42, 17, coat, d * 40 + 8 * sin(t * 4))
        oval(71, -94 + bob, 7, 9, ink)
        oval(73, -97 + bob, 2, 3, cream)
    else:
        if animal:
            tail = 23 + 13 * sin(t * 3)
            if hero == "cat":
                line(-36, -56, -87, -64, 18, shadow)
                line(-87, -64, -106, -128 + 15 * sin(t * 3), 18, coat)
                oval(-106, -128 + 15 * sin(t * 3), 10, 14, cream)
            elif hero == "rabbit":
                oval(-47, -60, 24, 24, cream)
            else:
                oval(-73, -67, 76, 32, coat, tail)
                oval(
                    -73 - 55 * cos(tail * pi / 180),
                    -67 - 55 * sin(tail * pi / 180),
                    25,
                    21,
                    cream,
                    tail,
                )
        for d in [-1, 1]:
            foot = 19 * d + (24 * d * cos(gait) if moving else 0)
            lift = 16 * max(0, d * sin(gait)) if moving else 0
            line(16 * d, -62 + bob, foot, -10 - lift, 23, shadow if d < 0 else coat)
            oval(foot + 4, -9 - lift, 17, 10, ink)
        oval(0, -78 + bob, 49, 67, coat)
        oval(17, -75 + bob, 26, 44, cream)
        raise_paw = (
            ease((u - 0.31) * 3)
            if action == "discover"
            else 1
            if action == "celebrate"
            else 1 - ease(3 * u)
            if action == "rest"
            else 0
        )
        line(36, -99 + bob, 55 + 48 * raise_paw, -57 + bob - 88 * raise_paw, 20, shadow)
        oval(55 + 48 * raise_paw, -57 + bob - 88 * raise_paw, 14, 14, cream)
        line(
            -28,
            -103 + bob,
            -30 + 16 * sin(t * 3) - jump,
            -57 + bob - 1.4 * jump,
            25,
            shadow,
        )
        # wind-blown scarf
        poly(
            [
                (0, -121 + bob),
                (-94, -143 + 8 * sin(t * 3)),
                (-130, -135),
                (-110, -121),
                (-118, -106),
                (-65, -116),
                (0, -95),
            ],
            (226, 49, 72),
        )
        oval(0, -117 + bob, 58, 19, (255, 67, 76))
        oy += round(z * (-175 + bob - look * 0.42))
        if animal:
            for d in [-1, 1]:
                if hero in ("rabbit", "dog"):
                    oval(d * 39, -67 if hero == "rabbit" else 1, 21, 82, shadow, d * 23)
                else:
                    poly([(d * 69, -7), (d * 66, -91), (d * 11, -44)], coat)
                    poly([(d * 60, -34), (d * 60, -72), (d * 31, -43)], ink)
        if hero == "robot":
            line(0, -49, -7, -89, 4, cream)
            oval(-7, -90, 9, 9, gold)
        oval(0, 0, 74, 60, coat)
        if hero == "person":
            oval(9, 4, 58, 50, (245, 172, 127))
        elif hero == "robot":
            oval(11, 0, 56, 42, cream)
        else:
            for d in [-1, 1]:
                oval(11 + d * 32, 22, 36, 24, cream, -d * 20)
            if hero == "cat":
                for d in [-1, 1]:
                    for j in [-1, 1]:
                        line(
                            11 + d * 45,
                            22 - look,
                            11 + d * 81,
                            22 - look + 9 * j,
                            2,
                            ink,
                        )
            poly(
                [(12, 10 - look), (36, 6 - look), (26, 21 - look)],
                gold if hero == "bird" else ink,
            )
        for d in [-1, 1]:
            ex = 16 + 31 * d + look * 0.45
            ey = -6 - look
            if 1.82 < t % 3.1 < 1.94 or action == "celebrate" or action == "rest":
                line(ex - 8, ey, ex, ey - 4, 4, ink)
                line(ex, ey - 4, ex + 8, ey, 4, ink)
            else:
                oval(ex, ey, 8, 12, ink)
                oval(ex + 3, ey - 4, 3, 4, cream)
            oval(ex - 3, ey + 17, 10, 4, (252, 124, 110))
    if action == "celebrate":
        for j in range(33):
            angle = j * 2.4
            size = 3 + 2 * sin(t * 6 + j)
            radius = (t * 90 + j * 21) % 335
            star(radius * cos(angle), radius * sin(angle), size, gold)
    return Image.fromarray(im)
