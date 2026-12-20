"""Last Light: procedural miniature set, perspective camera and analytic rig."""

from math import sin, cos, pi, radians, sqrt
import cv2
import numpy as np
from PIL import Image, ImageColor


def ease(x):
    x = max(0, min(x, 1))
    return x * x * (3 - 2 * x)


def contact(shot):
    d = shot["duration"]
    return d * 0.45 + min(d * 0.25, shot["stage"].get("pause", 0.5))


def render(project, shot, t):
    s = shot["stage"]
    a = s.get("action", "repair")
    cut = s.get("cut", "warm")
    u = t / shot["duration"]
    w, h = [project["output"][k] for k in ("width", "height")]
    # Camera targets and distance in stage metres.
    tx, ty, d, angle = {
        "walk": (-1.4 + u, 1.39, 11 - u, 12),
        "look": (-0.31, 1.38, 3.2, -19),
        "repair": (0.04, 1.32, 4.85 - 0.6 * u, 17 - 27 * u),
        "hold": (0.2, 1.65, 8 + 5 * u, -10),
    }[a]
    sky, low, sand = (29, 41, 75), (255, 164, 107), (103, 64, 64)
    if cut == "lonely":
        d *= 1.38
        tx += 0.6
        sky, low, sand = (13, 27, 56), (104, 171, 192), (33, 63, 84)
    if cut == "tense":
        d *= 0.84 + 0.09 * cos(pi * u)
        angle += 15 * u
        sky, low, sand = (38, 18, 52), (255, 101, 68), (90, 35, 43)
    theta = radians(angle + s.get("yaw", 0))
    c, b = cos(theta), sin(theta)
    f = w * s.get("lens", 50) / 36

    def proj(x, y, z):
        x -= tx
        depth = d + z * c + x * b
        k = f / max(0.2, depth)
        return round(w / 2 + (x * c - z * b) * k), round(h / 2 + (ty - y) * k), k

    rng = np.random.default_rng(21)
    horizon = int(h * 0.63)
    im = np.empty((h, w, 3), np.uint8)
    im[:horizon] = np.linspace(sky, low, horizon)[:, None, :]
    im[horizon:] = np.linspace(sand, (16, 20, 37), h - horizon)[:, None, :]

    def dot(x, y, r, col):
        cv2.circle(im, (x, y), max(1, round(r)), col, -1, cv2.LINE_AA)

    def line(p, q, col, width):
        cv2.line(im, p[:2], q[:2], col, max(1, round(width)), cv2.LINE_AA)

    for x, y in rng.random((80, 2)):
        dot(int(x * w), int(y * h * 0.32), 1, (157, 156, 167))
    sx = int(w * (0.22 - 0.19 * b))
    dot(sx, int(0.45 * h), 0.083 * h, (255, 236, 188))
    for j in range(3):
        col = tuple(
            int(v * (0.73 - 0.23 * j) + k * (0.27 + 0.23 * j)) for v, k in zip(low, sky)
        )
        pts = [
            (
                int(w * i / 100),
                int(
                    h
                    * (
                        0.48
                        + j * 0.051
                        + 0.055 * sin(i * 0.18 + 3 * j + b)
                        + 0.025 * sin(0.52 * i + j)
                        + 0.03 * rng.random()
                    )
                ),
            )
            for i in range(101)
        ]
        cv2.fillPoly(
            im, [np.int32(pts + [(w, horizon), (0, horizon)])], col, cv2.LINE_AA
        )
    for x, y, l in rng.random((260, 3)):
        yy = horizon + int(y * y * (h - horizon))
        line((int(x * w), yy), (int((x + 0.04 * l) * w), yy), sand, 1)
    dark = (20, 26, 42)
    steel = (57, 69, 88)
    pale = (233, 216, 189)
    rim = (255, 241, 203)
    amber = (239, 110, 44)
    visor = ImageColor.getrgb(project.get("assets", {}).get("visor", "#86FDFF"))

    def ball(p, r, col):
        x, y, k = proj(*p)
        dot(x, y, r * k, dark)
        dot(x, y, 0.92 * r * k, col)
        dot(
            x - int(0.26 * r * k),
            y - int(0.27 * r * k),
            0.55 * r * k,
            tuple(int(v * 0.73 + m * 0.27) for v, m in zip(col, rim)),
        )

    def rod(p, q, r, col):
        p, q = proj(*p), proj(*q)
        size = (p[2] + q[2]) * r
        line(p, q, dark, size)
        line(p, q, col, 0.81 * size)

    def shade(x):
        px, py, k = proj(x, 0, 0)
        cv2.ellipse(
            im,
            (px + int(k * 0.4), py),
            (int(k * 0.89), int(k * 0.074)),
            0,
            0,
            360,
            dark,
            -1,
        )

    dt = t - contact(shot)
    live = a == "hold" or (a == "repair" and dt >= 0)
    lamp = (100, 255, 207) if live else (255, 62, 30)
    shade(1)
    for z in [-0.26, 0.26]:
        for x in [0.51, 1.5]:
            rod((x, 0, z), (1, 0.85, 0), 0.065, steel)
    rod((1, 0.23, 0), (1, 2.43, 0), 0.17, steel)
    for i in range(4):
        rod((1, 0.45 + i * 0.17, 0), (1, 0.49 + i * 0.17, 0), 0.19, amber)
    rod((1, 1.36, 0), (0.48, 1.36, 0), 0.135, pale)
    socket = (0.48, 1.36, 0)
    ball(socket, 0.124, lamp)
    # Paraboloid petals with a moving feed.
    tilt = 0.26 + 0.47 * (ease(dt / 1.1) if a == "repair" else int(live))

    def dish(r, phi):
        v = r * cos(phi)
        y = r * r * 0.34
        return (
            1 + v * cos(tilt) - y * sin(tilt),
            2.31 + v * sin(tilt) + y * cos(tilt),
            r * sin(phi),
        )

    tip = (1 - 1.15 * sin(tilt), 2.31 + 1.15 * cos(tilt), 0)
    for i in range(24):
        phi = i * pi / 12
        if i % 8 == 0:
            rod(dish(0.87, phi), tip, 0.018, steel)
    for i in range(11, -13, -1):
        phi = i * pi / 12
        pts = [
            proj(*dish(r, q))[:2]
            for r, q in [
                (0, phi),
                (0.56, phi),
                (1.06, phi),
                (1.06, phi + pi / 12),
                (0.56, phi + pi / 12),
            ]
        ]
        cv2.fillPoly(
            im, [np.int32(pts)], pale if i >= 0 else (134, 129, 137), cv2.LINE_AA
        )
        line(pts[2], pts[3], rim, 3)
        line(pts[0], pts[1], steel, 1)
        line(pts[1], pts[2], steel, 1)
    ball(tip, 0.088, lamp)
    walk = a == "walk"
    phase = 2 * pi * u * 6
    x = -0.69 + s.get("x", 0) - (3.65 * (1 - u) if walk else 0)
    y = 0.035 * abs(sin(phase)) if walk else 0.009 * sin(4 * t)
    shade(x)
    for side in [1, -1]:
        z = side * 0.18
        foot = x + (0.152 * side * cos(phase) if walk else 0.1 * side)
        rise = 0.14 * max(0, -side * sin(phase)) if walk else 0
        knee = (x + 0.09 + 0.4 * (foot - x), 0.37 + rise, z)
        rod((x, 0.71 + y, z), knee, 0.103, pale)
        ball(knee, 0.1, steel)
        rod(knee, (foot, 0.12 + rise, z), 0.085, steel)
        rod((foot - 0.055, 0.11 + rise, z), (foot + 0.13, 0.11 + rise, z), 0.108, amber)
    back = (x + 0.22 + (0.16 * cos(phase) if walk else 0), 0.55 + y, 0.26)
    rod((x, 1.07 + y, 0.26), back, 0.087, pale)
    ball(back, 0.1, steel)
    rod((x, 0.74 + y, 0), (x, 1.12 + y, 0), 0.29, pale)
    ball((x, 1.04 + y, -0.2), 0.084, amber)
    rod((x - 0.21, 1.65 + y, 0), (x - 0.28, 2 + y, 0), 0.013, dark)
    ball((x - 0.28, 2 + y, 0), 0.046, visor)
    head = proj(x, 1.56 + y, 0)

    def oval(p, rx, ry, col):
        cv2.ellipse(
            im, p[:2], (int(p[2] * rx), int(p[2] * ry)), 0, 0, 360, col, -1, cv2.LINE_AA
        )

    oval(head, 0.41, 0.317, dark)
    oval(head, 0.39, 0.298, pale)
    gaze = 0.083 if live else -0.063 * ease(u * 4) if a == "look" else 0
    face = proj(x + 0.127, 1.56 + y + gaze, -0.22)
    oval(face, 0.257, 0.18, dark)
    for i in [0, 1]:
        oval(
            proj(x + 0.12 + 0.114 * i, 1.56 + y + gaze, -0.255),
            0.025,
            0.012 if 0.45 < u < 0.49 and a == "look" else 0.068,
            visor,
        )
    ball((x - 0.23, 1.56 + y, -0.24), 0.107, steel)
    # Wrist approaches a pre-contact hold, then locks to the socket.
    reach = 0
    if a == "repair":
        reach = (
            0.77 * ease(u / 0.32) + 0.23 * ease(1 + dt / (0.13 * shot["duration"]))
        ) * (1 - ease((dt - 0.85) / 1.05))
    shoulder = np.array([x, 1.09 + y, -0.26])
    wrist = (
        np.array([x + 0.24, 0.58 + y, -0.28]) * (1 - reach)
        + np.array([0.08, 1.36, 0]) * reach
    )
    delta = wrist - shoulder
    normal = np.cross(delta, [0, 0, 1])
    elbow = (wrist + shoulder) / 2 + normal / max(0.001, np.linalg.norm(normal)) * sqrt(
        max(0, 0.47**2 - delta @ delta / 4)
    )
    rod(shoulder, elbow, 0.099, amber)
    ball(shoulder, 0.143, pale)
    ball(elbow, 0.098, steel)
    rod(elbow, wrist, 0.094, pale)
    tool = wrist + [0.4, 0, 0]
    rod(wrist, tool, 0.037, visor)
    rod(wrist, wrist + [0.19, 0, 0], 0.078, amber)
    ball(wrist, 0.106, steel)
    if live:
        for point in [tip, socket]:
            xx, yy, k = proj(*point)
            radius = int(k * (0.25 + 0.09 * sin(7 * t)))
            x1, y1 = max(0, xx - radius), max(0, yy - radius)
            x2, y2 = min(w, xx + radius), min(h, yy + radius)
            if x1 < x2 and y1 < y2:
                Y, X = np.ogrid[y1:y2, x1:x2]
                glow = np.maximum(0, 1 - np.hypot(Y - yy, X - xx) / radius) ** 2
                region = im[y1:y2, x1:x2]
                region[:] = np.minimum(255, region + glow[:, :, None] * lamp)
    return Image.fromarray(im)
