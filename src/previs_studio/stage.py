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


def valley(im, proj, pitch, f, pulse, sky, low):
    """Emit distant peaks, dry lake grid and depth-sorted dishes in camera order."""
    h, w = im.shape[:2]
    horizon = h * 0.5 - f * sin(pitch) / cos(pitch)
    v = np.arange(h)
    top = np.clip((v - horizon + h * 0.53) / (h * 0.53), 0, 1)
    bottom = np.clip((v - horizon) / h, 0, 1) ** 0.48
    color = np.array(sky) + (np.subtract(low, sky) * top[:, None])
    color[v >= horizon] = np.array((156, 91, 83)) + bottom[v >= horizon, None] * (
        -130,
        -65,
        -41,
    )
    im[:] = np.clip(color, 0, 255).astype("uint8")[:, None]

    def line(p, q, col, n=1):
        cv2.line(im, p[:2], q[:2], col, max(1, int(n)), cv2.LINE_AA)

    def polygon(points, c):
        cv2.fillPoly(im, [np.int32([p[:2] for p in points])], c, cv2.LINE_AA)

    def flare(p, r, c):
        x, y = p[:2]
        r = max(2, min(int(r), w))
        x0, y0 = max(0, x - r), max(0, y - r)
        x1, y1 = min(w, x + r), min(h, y + r)
        if x0 >= x1 or y0 >= y1:
            return
        j, i = np.ogrid[y0:y1, x0:x1]
        lum = np.clip(1 - ((i - x) ** 2 + (j - y) ** 2) / r**2, 0, 1) ** 4
        patch = im[y0:y1, x0:x1]
        patch[:] = np.minimum(255, patch + lum[:, :, None] * c)

    sun = proj(-48, 24, 195)
    flare(sun, w * 0.34, (94, 53, 12))
    cv2.circle(im, sun[:2], max(1, int(sun[2] * 11)), (255, 251, 209), -1, cv2.LINE_AA)
    rng = np.random.default_rng(245)
    for j in range(3):
        peaks = []
        for i in range(-80, 81):
            phi = i * 0.023
            dist = 142 - j * 42
            y = dist * (
                0.115 - 0.04 * j + 0.034 * sin(phi * 12 + 2 * j) + 0.065 * rng.random()
            )
            p = proj(dist * sin(phi), y, dist * cos(phi))
            if p[2] < f / 5:
                peaks.append(p)
        col = [(202, 111, 91), (148, 76, 88), (94, 57, 79)][j]
        floor = int(horizon + h * 0.035 * j)
        for left, right in zip(peaks, peaks[1:]):
            if right[0] < 0 or left[0] > w:
                continue
            polygon([left, right, (right[0], floor), (left[0], floor)], col)
            if right[1] < left[1]:
                polygon(
                    [left, right, (left[0] - w * 0.015, floor)],
                    [(247, 163, 105), (182, 97, 90), (134, 77, 85)][j],
                )
    for z in range(-26, 60, 3):
        pts = [proj(x, 0, z) for x in range(-55, 56, 4)]
        for p, q in zip(pts, pts[1:]):
            if max(p[2], q[2]) < f / 2:
                line(p, q, (132, 78, 78))
    for x in range(-45, 46, 4):
        p = proj(x, 0, 46)
        for z in range(44, -32, -3):
            q = proj(x, 0, z)
            if q[2] < f / 2:
                line(p, q, (132, 78, 78))
            p = q
    steel = (39, 32, 56)
    edge = (255, 181, 100)
    light = (127, 255, 236)
    towers = []
    for row in range(-3, 8):
        for column in range(-6, 7):
            x = column * 8 + 1 + 4 * (row % 2)
            z = row * 8
            if z == 0 or (z < 0 and pulse < 0) or (z < 0 and abs(x) < 5):
                continue
            base = proj(x, 0, z)
            if base[2] >= f / 2 or abs(base[0] - w / 2) > w * 0.5 + base[2] * 2:
                continue
            towers.append((base[2], x, z))

    def draw_towers(front):
        for k, x, z in sorted(towers):
            if (k > proj(1, 0, 0)[2]) != front:
                continue
            base = proj(x, 0, z)
            if base[1] < 0 or base[1] > h + k * 5:
                continue
            age = pulse - 0.025 * sqrt((x - 1) ** 2 + z * z)
            live = age >= 0
            tilt = 0.3 + 0.75 * ease(age * 3) + 0.11 * sin(x + z)
            hub = proj(x, 2.35, z)
            end = proj(x + 1.3, -0.01, z - 1.3)
            line(base, end, steel, k * 0.23)
            for dx in [-0.65, 0.65]:
                line(proj(x + dx, 0, z), proj(x, 1, z), steel, k * 0.1)
            line(base, hub, steel, k * 0.21)
            line(proj(x - 0.07, 0.15, z), proj(x - 0.07, 2.35, z), edge, k * 0.04)
            tip = proj(x - sin(tilt) * 1.46, 2.35 + cos(tilt) * 1.46, z)
            ring = []
            for i in range(16):
                a = i * pi / 8
                ring.append(
                    proj(
                        x + 1.4 * cos(a) * cos(tilt) - 0.5 * sin(tilt),
                        2.35 + 1.4 * cos(a) * sin(tilt) + 0.5 * cos(tilt),
                        z + 1.4 * sin(a),
                    )
                )
            for i, p in enumerate(ring):
                q = ring[i - 1]
                polygon(
                    [hub, p, q],
                    [(232, 159, 105), (185, 112, 95), (86, 67, 92), (54, 48, 73)][
                        i // 4
                    ],
                )
                line(p, q, light if live else edge)
            for p in ring[::8]:
                line(p, tip, steel)
            cv2.circle(
                im,
                tip[:2],
                max(1, round(k * 0.11)),
                light if live else (239, 89, 56),
                -1,
                cv2.LINE_AA,
            )
            if live:
                flare(tip, k * (0.82 + 1.3 * (1 - ease(age * 3))), (20, 195, 180))
                if age < 0.32:
                    line(
                        tip,
                        proj(x - sin(tilt) * 1.46, 4 + age * 25, z),
                        light,
                        k * 0.032,
                    )

    draw_towers(False)
    return draw_towers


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
    array = s.get("array", False)
    pitch = 0.0
    if array:
        if a == "hold":
            crane = ease(u)
            d = 6 + 34 * crane
            pitch = -0.11 + 0.58 * crane
            angle += 25 * sin(pi * u) - 12 * crane
            ty = 1.4 - 1.4 * crane
        elif a == "walk":
            angle += 10 - 22 * u
            pitch = -0.07 + 0.09 * u
        elif a == "repair":
            angle += 12 - 22 * u
            pitch = 0.04 * sin(u * pi)
    theta = radians(angle + s.get("yaw", 0))
    c, b = cos(theta), sin(theta)
    f = w * s.get("lens", 50) / 36

    def proj(x, y, z):
        x -= tx
        if array:
            forward = z * c + x * b
            depth = d + forward * cos(pitch) + (ty - y) * sin(pitch)
            k = f / max(0.2, depth)
            return (
                round(w / 2 + (x * c - z * b) * k),
                round(h / 2 + ((ty - y) * cos(pitch) - forward * sin(pitch)) * k),
                k,
            )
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
    if array:
        finish = valley(im, proj, pitch, f, u * 1.43 if a == "hold" else -1, sky, low)
    model = project.get("assets", {}).get("model")
    if model:
        from .errors import PrevisError

        try:
            draw_mesh(im, proj, model)
        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            OverflowError,
            RecursionError,
            AttributeError,
        ) as exc:
            raise PrevisError(
                "Invalid stage prop",
                "Use an embedded static GLB within the limits in docs/STAGE.md.",
                status=422,
            ) from exc
    focus = s.get("focus", 0)
    if focus:
        im = cv2.GaussianBlur(im, (0, 0), max(0.1, min(12, focus * h / 85)))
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
        if array:
            cv2.ellipse(
                im,
                (x, y),
                (max(1, int(r * k)),) * 2,
                0,
                144,
                277,
                (255, 185, 98),
                max(1, int(k * r * 0.13)),
                cv2.LINE_AA,
            )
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
        if array:
            offset = round(size * 0.29)
            line(
                (p[0] - offset, p[1]),
                (q[0] - offset, q[1]),
                (252, 174, 98),
                size * 0.085,
            )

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
    if array:
        cv2.ellipse(
            im,
            head[:2],
            (int(head[2] * 0.4), int(head[2] * 0.305)),
            0,
            138,
            280,
            (255, 188, 106),
            max(1, int(head[2] * 0.028)),
            cv2.LINE_AA,
        )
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
    if array:
        finish(True)
    return Image.fromarray(im)


def mesh(model):
    """Decode a bounded subset of GLB with no network or filesystem resolution."""
    import base64
    import struct
    import json

    def require(ok):
        if not ok:
            raise ValueError("Expected an embedded static GLB 2.0 triangle mesh")

    require(isinstance(model, str) and len(model) <= 4194304)
    raw = base64.b64decode(model, validate=True)
    require(
        len(raw) >= 28 and struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw))
    )
    size, tag = struct.unpack_from("<I4s", raw, 12)
    require(tag == b"JSON" and size <= 262144 and size + 28 <= len(raw))
    doc = json.loads(raw[20 : 20 + size])
    n, tag = struct.unpack_from("<I4s", raw, 20 + size)
    require(tag == b"BIN\0" and size + n + 28 == len(raw))
    require(len(doc["buffers"]) == 1 and "uri" not in doc["buffers"][0])
    length = doc["buffers"][0]["byteLength"]
    require(0 < length <= n)

    def accessor(idx, position):
        require(isinstance(idx, int) and idx >= 0)
        acc = doc["accessors"][idx]
        require(acc["bufferView"] >= 0)
        view = doc["bufferViews"][acc["bufferView"]]
        require(view["buffer"] == 0 and "sparse" not in acc)
        count = acc["count"]
        require(0 < count <= 6144)
        if position:
            require(acc["componentType"] == 5126 and acc["type"] == "VEC3")
            dt = np.dtype("<f4")
            cols = 3
        else:
            require(acc["type"] == "SCALAR")
            dt = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4"}[acc["componentType"]])
            cols = 1
        stride = view.get("byteStride", dt.itemsize * cols)
        start = view.get("byteOffset", 0)
        offset = acc.get("byteOffset", 0)
        require(start >= 0 and offset >= 0 and dt.itemsize * cols <= stride <= 252)
        require(
            offset + (count - 1) * stride + cols * dt.itemsize
            <= view["byteLength"]
            <= length - start
        )
        return np.ndarray(
            (count, cols), dt, raw, 28 + size + start + offset, (stride, dt.itemsize)
        )

    p = doc["meshes"][0]["primitives"][0]
    require(p.get("mode", 4) == 4)
    verts = accessor(p["attributes"]["POSITION"], True).astype(float)
    indices = (
        accessor(p["indices"], False).ravel()
        if "indices" in p
        else np.arange(len(verts))
    )
    require(len(indices) % 3 == 0 and indices.max() < len(verts))
    span = np.ptp(verts, axis=0).max()
    require(np.isfinite(verts).all() and span > 0)
    verts = (verts - verts.min(0)) * 1.75 / span
    verts[:, [0, 2]] -= verts[:, [0, 2]].max(0) / 2
    verts += (-1.9, 0, 2.5)
    return verts, indices.reshape(-1, 3)


def draw_mesh(im, proj, model):
    verts, faces = mesh(model)
    h, w = im.shape[:2]
    pix = np.array([proj(*v) for v in verts])
    zbuf = np.zeros((h, w), np.float32)
    budget = 12_000_000
    for face in faces:
        points = pix[face]
        x0, y0 = np.maximum(points[:, :2].min(0).astype(int), 0)
        x1, y1 = np.minimum(points[:, :2].max(0).astype(int) + 1, [w, h])
        if x0 >= x1 or y0 >= y1:
            continue
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = points
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if not det:
            continue
        budget -= (x1 - x0) * (y1 - y0)
        if budget < 0:
            raise ValueError("GLB triangle overdraw exceeds stage budget")
        y, x = np.ogrid[y0:y1, x0:x1]
        A = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
        B = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
        C = 1 - A - B
        z = A * az + B * bz + C * cz
        old = zbuf[y0:y1, x0:x1]
        visible = (A >= 0) & (B >= 0) & (C >= 0) & (z > old)
        old[visible] = z[visible]
        a, b, c = verts[face]
        normal = np.cross(b - a, c - a)
        light = abs(normal @ [-0.6, 0.8, 0]) / max(1e-8, np.linalg.norm(normal))
        im[y0:y1, x0:x1][visible] = np.array([80, 81, 100]) + light * np.array(
            [160, 118, 61]
        )
