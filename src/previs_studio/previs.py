"""Zero-cost local programmatic previs renderer (2.5D storyboard)."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from previs_studio.ffmpeg_util import RgbStreamEncoder, probe_video
from previs_studio.paths import contained_path, require_safe_shot_id
from previs_studio.project import default_output_dir, load_project


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def project_render_fingerprint(project: dict[str, Any]) -> str:
    payload = {
        "engine": 3,
        "assets": project.get("assets"),
        "output": {"director_hud": True, **project["output"]},
        "scene": project.get("scene"),
        "shots": project.get("shots"),
    }
    blob = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/macos/Inter-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:\\Windows\\Fonts\\arial.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:\\Windows\\Fonts\\arialbd.ttf",
]


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_CANDIDATES
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def interpolate_keyframes(keyframes: list[dict[str, Any]] | None, t: float) -> dict[str, float]:
    if not keyframes:
        return {"x": 0.5, "y": 0.7, "scale": 1.0, "rotation": 0.0, "opacity": 1.0}
    frames = sorted(keyframes, key=lambda k: float(k["t"]))
    if t <= float(frames[0]["t"]):
        src = frames[0]
        return {
            "x": float(src.get("x", 0.5)),
            "y": float(src.get("y", 0.7)),
            "scale": float(src.get("scale", 1.0)),
            "rotation": float(src.get("rotation", 0.0)),
            "opacity": float(src.get("opacity", 1.0)),
        }
    if t >= float(frames[-1]["t"]):
        src = frames[-1]
        return {
            "x": float(src.get("x", 0.5)),
            "y": float(src.get("y", 0.7)),
            "scale": float(src.get("scale", 1.0)),
            "rotation": float(src.get("rotation", 0.0)),
            "opacity": float(src.get("opacity", 1.0)),
        }
    for left, right in zip(frames, frames[1:]):
        t0 = float(left["t"])
        t1 = float(right["t"])
        if t0 <= t <= t1:
            u = 0.0 if t1 == t0 else _ease((t - t0) / (t1 - t0))
            return {
                "x": _lerp(float(left.get("x", 0.5)), float(right.get("x", 0.5)), u),
                "y": _lerp(float(left.get("y", 0.7)), float(right.get("y", 0.7)), u),
                "scale": _lerp(float(left.get("scale", 1.0)), float(right.get("scale", 1.0)), u),
                "rotation": _lerp(float(left.get("rotation", 0.0)), float(right.get("rotation", 0.0)), u),
                "opacity": _lerp(float(left.get("opacity", 1.0)), float(right.get("opacity", 1.0)), u),
            }
    src = frames[-1]
    return {
        "x": float(src.get("x", 0.5)),
        "y": float(src.get("y", 0.7)),
        "scale": float(src.get("scale", 1.0)),
        "rotation": float(src.get("rotation", 0.0)),
        "opacity": float(src.get("opacity", 1.0)),
    }


def camera_pose(shot: dict[str, Any], t: float) -> dict[str, float]:
    camera = shot.get("camera") or {"move": "static"}
    duration = max(float(shot["duration"]), 1e-6)
    u = _ease(t / duration)
    start = camera.get("from") or {}
    end = camera.get("to") or {}
    move = camera.get("move", "static")
    x0, y0, z0 = float(start.get("x", 0.0)), float(start.get("y", 0.0)), float(start.get("zoom", 1.0))
    x1, y1, z1 = float(end.get("x", x0)), float(end.get("y", y0)), float(end.get("zoom", z0))
    if move == "static":
        return {"x": x0, "y": y0, "zoom": z0, "orbit": 0.0}
    if move == "pan":
        return {"x": _lerp(x0, x1, u), "y": _lerp(y0, y1, u), "zoom": z0, "orbit": 0.0}
    if move == "zoom":
        return {"x": x0, "y": y0, "zoom": _lerp(z0, z1 if z1 else 1.15, u), "orbit": 0.0}
    # orbit: lateral drift plus a gentle zoom breathe
    orbit = math.sin(u * math.pi)
    return {
        "x": _lerp(x0, x1 if x1 else 36.0, u),
        "y": _lerp(y0, y1, u) + 6.0 * orbit,
        "zoom": _lerp(z0, z1 if z1 else 1.12, u),
        "orbit": orbit,
    }


def _palette(project: dict[str, Any], shot: dict[str, Any]) -> dict[str, tuple[int, int, int]]:
    scene = project.get("scene") or {}
    merged = {
        "sky": "#1B2744",
        "horizon": "#E08A3C",
        "ground": "#2A2218",
        "accent": "#00E5FF",
        "fill": "#C45C26",
        "ink": "#F4EFE6",
    }
    merged.update(scene.get("palette") or {})
    merged.update(shot.get("palette") or {})
    return {k: hex_to_rgb(v) for k, v in merged.items()}


def _lighting(project: dict[str, Any], shot: dict[str, Any]) -> str:
    return shot.get("lighting") or (project.get("scene") or {}).get("lighting") or "dusk"


def _draw_background(
    draw: ImageDraw.ImageDraw,
    width: int,
    height: int,
    palette: dict[str, tuple[int, int, int]],
    lighting: str,
    camera: dict[str, float],
) -> None:
    horizon_y = int(height * (0.58 + camera["y"] * 0.0008))
    sky = palette["sky"]
    horizon = palette["horizon"]
    ground = palette["ground"]
    for y in range(height):
        if y < horizon_y:
            u = y / max(horizon_y, 1)
            if lighting in {"dusk", "dawn"}:
                color = tuple(int(_lerp(sky[i], horizon[i], u ** 1.35)) for i in range(3))
            elif lighting == "night":
                color = tuple(int(_lerp(sky[i] * 0.45, sky[i], u)) for i in range(3))
            elif lighting == "studio":
                color = tuple(int(_lerp(40, sky[i], 0.65)) for i in range(3))
            else:
                color = tuple(int(_lerp(min(255, sky[i] + 50), horizon[i], u * 0.4)) for i in range(3))
        else:
            u = (y - horizon_y) / max(height - horizon_y, 1)
            color = tuple(int(_lerp(horizon[i] * 0.35 + ground[i] * 0.65, ground[i], u)) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)

    if lighting == "night":
        rng = np.random.default_rng(7)
        for _ in range(40):
            sx = int(rng.integers(0, width))
            sy = int(rng.integers(0, max(horizon_y - 8, 1)))
            draw.point((sx, sy), fill=(230, 230, 240))

    # Perspective ground grid
    vanish_x = width * 0.5 - camera["x"] * 0.35
    grid = tuple(min(255, c + 28) for c in ground)
    for i in range(-8, 9):
        x_bottom = width * 0.5 + i * width * 0.12 - camera["x"]
        draw.line([(vanish_x, horizon_y), (x_bottom, height)], fill=grid, width=1)
    for j in range(1, 8):
        yy = horizon_y + int((height - horizon_y) * (j / 8) ** 1.4)
        draw.line([(0, yy), (width, yy)], fill=grid, width=1)

    # Distant ridge
    ridge = []
    for x in range(0, width + 8, 8):
        wave = math.sin((x + camera["x"] * 2) * 0.012) * 10 + math.sin(x * 0.03) * 4
        ridge.append((x, horizon_y - 18 + wave - camera["orbit"] * 6))
    ridge += [(width, horizon_y), (0, horizon_y)]
    ridge_color = tuple(max(0, c - 18) for c in ground)
    draw.polygon(ridge, fill=ridge_color)


def _shadow(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float) -> None:
    w = 46 * scale
    h = 10 * scale
    draw.ellipse([cx - w, cy - h * 0.2, cx + w, cy + h], fill=(0, 0, 0, 70))


def _draw_robot(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 52 * scale
    _shadow(draw, x, y + 4, scale)
    body = [x - 0.38 * s, y - 1.15 * s, x + 0.38 * s, y - 0.28 * s]
    draw.rounded_rectangle(body, radius=int(8 * scale), fill=color, outline=ink, width=2)
    head = [x - 0.32 * s, y - 1.72 * s, x + 0.32 * s, y - 1.12 * s]
    draw.rounded_rectangle(head, radius=int(10 * scale), fill=color, outline=ink, width=2)
    visor = [x - 0.22 * s, y - 1.58 * s, x + 0.22 * s, y - 1.32 * s]
    draw.rounded_rectangle(visor, radius=int(6 * scale), fill=accent)
    draw.line([(x, y - 1.72 * s), (x, y - 1.98 * s)], fill=ink, width=2)
    draw.ellipse([x - 4 * scale, y - 2.08 * s, x + 4 * scale, y - 1.94 * s], fill=accent)
    draw.rectangle([x - 0.18 * s, y - 0.28 * s, x - 0.06 * s, y], fill=color, outline=ink)
    draw.rectangle([x + 0.06 * s, y - 0.28 * s, x + 0.18 * s, y], fill=color, outline=ink)
    draw.line([(x - 0.38 * s, y - 0.95 * s), (x - 0.62 * s, y - 0.55 * s)], fill=color, width=max(3, int(5 * scale)))
    draw.line([(x + 0.38 * s, y - 0.95 * s), (x + 0.62 * s, y - 0.55 * s)], fill=color, width=max(3, int(5 * scale)))
    if label:
        draw.text((x, y - 2.22 * s), label, font=_font(max(11, int(13 * scale)), bold=True), fill=ink, anchor="mm")


def _draw_human(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 52 * scale
    _shadow(draw, x, y + 4, scale)
    draw.ellipse([x - 0.22 * s, y - 1.85 * s, x + 0.22 * s, y - 1.40 * s], fill=accent, outline=ink)
    draw.polygon(
        [(x, y - 1.40 * s), (x - 0.32 * s, y - 0.45 * s), (x + 0.32 * s, y - 0.45 * s)],
        fill=color,
        outline=ink,
    )
    draw.line([(x - 0.12 * s, y - 0.45 * s), (x - 0.16 * s, y)], fill=color, width=max(3, int(5 * scale)))
    draw.line([(x + 0.12 * s, y - 0.45 * s), (x + 0.16 * s, y)], fill=color, width=max(3, int(5 * scale)))
    if label:
        draw.text((x, y - 2.05 * s), label, font=_font(max(11, int(13 * scale)), bold=True), fill=ink, anchor="mm")


def _draw_dish(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 90 * scale
    _shadow(draw, x, y + 6, scale * 1.3)
    draw.rectangle([x - 4 * scale, y - 0.85 * s, x + 4 * scale, y], fill=tuple(max(0, c - 30) for c in color))
    dish = [x - 0.55 * s, y - 1.35 * s, x + 0.55 * s, y - 0.55 * s]
    draw.ellipse(dish, fill=color, outline=ink, width=2)
    draw.arc(dish, start=200, end=340, fill=accent, width=3)
    draw.line([(x, y - 0.95 * s), (x + 0.28 * s, y - 1.18 * s)], fill=ink, width=2)
    draw.ellipse([x + 0.24 * s, y - 1.24 * s, x + 0.34 * s, y - 1.12 * s], fill=accent)
    if label:
        draw.text((x, y - 1.52 * s), label, font=_font(max(11, int(13 * scale)), bold=True), fill=ink, anchor="mm")


def _draw_sign(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, text: str | None, ink) -> None:
    s = 70 * scale
    draw.rectangle([x - 3, y - 0.7 * s, x + 3, y], fill=ink)
    board = [x - 0.7 * s, y - 1.25 * s, x + 0.7 * s, y - 0.7 * s]
    draw.rounded_rectangle(board, radius=6, fill=color, outline=accent, width=2)
    caption = text or label or "SIGN"
    draw.text((x, y - 0.98 * s), caption, font=_font(max(12, int(16 * scale)), bold=True), fill=ink, anchor="mm")


def _draw_crate(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 36 * scale
    _shadow(draw, x, y + 3, scale)
    draw.rectangle([x - s, y - 1.1 * s, x + s, y], fill=color, outline=ink, width=2)
    draw.line([(x - s, y - 0.55 * s), (x + s, y - 0.55 * s)], fill=accent, width=2)
    if label:
        draw.text((x, y - 1.28 * s), label, font=_font(max(11, int(12 * scale))), fill=ink, anchor="mm")


def _draw_creature(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 48 * scale
    _shadow(draw, x, y + 3, scale)
    draw.ellipse([x - 0.55 * s, y - 0.85 * s, x + 0.55 * s, y], fill=color, outline=ink, width=2)
    draw.ellipse([x + 0.18 * s, y - 0.62 * s, x + 0.38 * s, y - 0.42 * s], fill=accent)
    if label:
        draw.text((x, y - 1.05 * s), label, font=_font(max(11, int(13 * scale)), bold=True), fill=ink, anchor="mm")


def _draw_custom(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, color, accent, label: str | None, ink) -> None:
    s = 28 * scale
    draw.regular_polygon((x, y - s, s), n_sides=6, fill=color, outline=ink)
    if label:
        draw.text((x, y - 2.2 * s), label, font=_font(12), fill=ink, anchor="mm")


DRAWERS = {
    "robot": _draw_robot,
    "human": _draw_human,
    "dish": _draw_dish,
    "crate": _draw_crate,
    "creature": _draw_creature,
    "custom": _draw_custom,
}


def _current_beat(shot: dict[str, Any], t: float) -> str:
    label = ""
    for beat in sorted(shot.get("beats") or [], key=lambda b: float(b["t"])):
        if float(beat["t"]) <= t + 1e-6:
            label = str(beat["label"])
    return label


def _format_tc(seconds: float, fps: float) -> str:
    total_frames = int(round(seconds * fps))
    ff = int(round(fps))
    frames = total_frames % max(ff, 1)
    whole = total_frames // max(ff, 1)
    ss = whole % 60
    mm = (whole // 60) % 60
    hh = whole // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{frames:02d}"


def _draft(project, shot, t, width, height):
    palette = _palette(project, shot)
    lighting = _lighting(project, shot)
    camera = camera_pose(shot, t)
    image = Image.new("RGB", (width, height), palette["sky"])
    draw = ImageDraw.Draw(image)
    _draw_background(draw, width, height, palette, lighting, camera)

    entities: list[tuple[float, dict[str, Any], str]] = []
    for prop in shot.get("props") or []:
        pose = interpolate_keyframes(prop.get("keyframes"), t)
        entities.append((pose["y"], prop, "prop"))
    for actor in shot.get("actors") or []:
        pose = interpolate_keyframes(actor.get("keyframes"), t)
        entities.append((pose["y"], actor, "actor"))
    entities.sort(key=lambda item: item[0])

    zoom = camera["zoom"]
    image_rgba = image.convert("RGBA")
    for _, entity, _kind in entities:
        pose = interpolate_keyframes(entity.get("keyframes"), t)
        opacity = float(pose.get("opacity", 1.0))
        if opacity <= 0:
            continue
        depth = 0.72 + 0.45 * pose["y"]
        scale = pose["scale"] * depth * zoom
        px = pose["x"] * width - camera["x"] * zoom + camera["orbit"] * 18
        py = pose["y"] * height - camera["y"] * zoom
        color = hex_to_rgb(entity.get("color") or "#C0C8D4")
        accent = hex_to_rgb(entity.get("accent") or entity.get("color") or "#00E5FF")
        ink = palette["ink"]
        kind = entity.get("kind", "custom")
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        layer_draw = ImageDraw.Draw(layer)
        if kind == "sign":
            _draw_sign(layer_draw, px, py, scale, color, accent, entity.get("label"), entity.get("text"), ink)
        else:
            drawer = DRAWERS.get(kind, _draw_custom)
            drawer(layer_draw, px, py, scale, color, accent, entity.get("label"), ink)
        if opacity < 1:
            alpha = layer.getchannel("A").point(lambda value, factor=opacity: int(value * factor))
            layer.putalpha(alpha)
        image_rgba = Image.alpha_composite(image_rgba, layer)

    image = image_rgba.convert("RGB")

    return image


def render_frame(
    project: dict[str, Any],
    shot: dict[str, Any],
    t: float,
    *,
    global_time: float,
    hud: bool,
) -> Image.Image:
    width = int(project["output"]["width"])
    height = int(project["output"]["height"])
    fps = float(project["output"]["fps"])
    if "story" in shot:
        from .story_media import compose
        image = compose(project, shot, t)
    elif "stage" in shot:
        from .stage import render
        image = render(project, shot, t)
    else:
        image = _draft(project, shot, t, width, height)

    if hud:
        hud_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        hdraw = ImageDraw.Draw(hud_layer)
        hdraw.rectangle([0, 0, width, 36], fill=(8, 10, 16, 170))
        hdraw.rectangle([0, height - 34, width, height], fill=(8, 10, 16, 170))
        title = f"{shot.get('id')}  {shot.get('title') or ''}".strip()
        hdraw.text((12, 18), title, font=_font(14, bold=True), fill=(244, 239, 230, 255), anchor="lm")
        hdraw.text((width - 12, 18), _format_tc(global_time, fps), font=_font(14), fill=(0, 229, 255, 255), anchor="rm")
        beat = _current_beat(shot, t)
        cam = (shot.get("camera") or {}).get("move", "static")
        hdraw.text((12, height - 17), f"beat: {beat or '—'}   cam: {cam}", font=_font(13), fill=(244, 239, 230, 255), anchor="lm")
        # Beat ticks
        duration = float(shot["duration"])
        bar_x0, bar_x1 = width * 0.42, width * 0.96
        hdraw.line([(bar_x0, height - 17), (bar_x1, height - 17)], fill=(120, 130, 150, 255), width=2)
        for beat_item in shot.get("beats") or []:
            bx = bar_x0 + (bar_x1 - bar_x0) * (float(beat_item["t"]) / max(duration, 1e-6))
            hdraw.polygon([(bx, height - 24), (bx + 4, height - 17), (bx, height - 10), (bx - 4, height - 17)], fill=(224, 138, 60, 255))
        play_x = bar_x0 + (bar_x1 - bar_x0) * (t / max(duration, 1e-6))
        hdraw.rectangle([play_x - 1, height - 26, play_x + 1, height - 8], fill=(0, 229, 255, 255))
        image = Image.alpha_composite(image.convert("RGBA"), hud_layer).convert("RGB")
    return image


def _shot_frame_count(shot: dict[str, Any], fps: float) -> int:
    return max(1, int(round(float(shot["duration"]) * fps)))


def iter_previs_frames(project: dict[str, Any], *, hud: bool | None = None) -> Iterable[tuple[np.ndarray, dict[str, Any]]]:
    fps = float(project["output"]["fps"])
    use_hud = project["output"].get("director_hud", True) if hud is None else hud
    global_frame = 0
    for shot in project["shots"]:
        count = _shot_frame_count(shot, fps)
        for i in range(count):
            t = i / fps
            global_time = global_frame / fps
            image = render_frame(project, shot, t, global_time=global_time, hud=use_hud)
            yield np.asarray(image), {"shot": shot["id"], "t": t, "frame": i, "global_frame": global_frame}
            global_frame += 1


def _keyframe_times(shot: dict[str, Any]) -> list[float]:
    duration = float(shot["duration"])
    times = {0.0, max(0.0, duration - 1e-3)}
    if "story" in shot:
        times.add(duration*.68)
    for beat in shot.get("beats") or []:
        times.add(min(duration, float(beat["t"])))
    return sorted(times)


def render_previs(
    project_path: str | Path,
    out_dir: str | Path | None = None,
    *,
    hud: bool | None = None,
    clean: bool = False,
) -> dict[str, Any]:
    project_path = Path(project_path)
    project = load_project(project_path)
    if clean:
        hud=False
        for shot in project["shots"]:
            if "story" in shot:
                shot["story"]["subtitles"]=False
    output = Path(out_dir) if out_dir else default_output_dir(project_path)
    output.mkdir(parents=True, exist_ok=True)
    key_dir = contained_path(output, "keyframes")
    key_dir.mkdir(parents=True, exist_ok=True)
    shots_dir = contained_path(output, "shots")
    shots_dir.mkdir(parents=True, exist_ok=True)
    width = int(project["output"]["width"])
    height = int(project["output"]["height"])
    fps = float(project["output"]["fps"])

    mp4_path = contained_path(output, "previs.mp4")
    shot_counts = {require_safe_shot_id(shot["id"]): 0 for shot in project["shots"]}
    shot_paths = {
        shot_id: contained_path(output, "shots", f"{shot_id}.mp4") for shot_id in shot_counts
    }
    use_hud = project["output"].get("director_hud", True) if hud is None else hud
    project = {**project, "output": {**project["output"], "director_hud": use_hud}}
    report_path = contained_path(output, "previs_report.json")
    try:
        previous = json.loads(report_path.read_text())
        cache = {row["id"]: row for row in previous["shots"]}
    except (OSError, ValueError, KeyError, TypeError):
        cache = {}
    frame_count = 0
    reused = []
    metadata = {}
    with tempfile.TemporaryDirectory(dir=output) as folder:
        work = Path(folder)
        for shot in project["shots"]:
            sid = shot["id"]
            dest = shot_paths[sid]
            count = shot_counts[sid] = _shot_frame_count(shot, fps)
            visual = {k: v for k, v in shot.items() if k != "audio"}
            key = project_render_fingerprint({**project, "shots": [visual]})
            if use_hud:
                key += f":{frame_count}"
            old = cache.get(sid, {})
            if old.get("key") == key and dest.is_file() and old.get("digest") == digest(dest):
                reused.append(sid)
            else:
                temp = work / "clip.mp4"
                encoder = RgbStreamEncoder(temp, width=width, height=height, fps=fps)
                try:
                    for i in range(count):
                        image = render_frame(project, shot, i/fps, global_time=(frame_count+i)/fps, hud=use_hud)
                        encoder.write(np.asarray(image))
                    encoder.close()
                except BaseException:
                    encoder.abort()
                    raise
                temp.replace(dest)
            metadata[sid] = {"key": key, "digest": digest(dest)}
            frame_count += count
        playlist = work / "clips.txt"
        playlist.write_text("".join(f"file '../shots/{sid}.mp4'\n" for sid in shot_paths))
        full = work / "full.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i",
                        str(playlist), "-c", "copy", "-movflags", "+faststart", str(full)], check=True)
        if any("story" in shot or "stage" in shot or shot.get("audio") for shot in project["shots"]):
            from .sound import mux
            mux(project, full)
        full.replace(mp4_path)

    keyframes = []
    global_offset = 0.0
    use_hud = project["output"].get("director_hud", True) if hud is None else hud
    for shot in project["shots"]:
        shot_id = require_safe_shot_id(shot["id"])
        last = shot_counts[shot_id] - 1
        frames = {min(last, max(0, math.ceil(t*fps-1e-8))) for t in _keyframe_times(shot)}
        for frame in sorted(frames):
            t = frame / fps
            image = render_frame(project, shot, t, global_time=global_offset + t, hud=use_hud)
            name = f"{shot_id}_t{t:.2f}.png"
            path = contained_path(output, "keyframes", name)
            image.save(path)
            keyframes.append({"shot": shot_id, "t": t, "path": str(path), "digest": digest(path)})
        global_offset += shot_counts[shot_id] / fps

    probe = probe_video(mp4_path)
    report = {
        "ok": True,
        "project": str(project_path),
        "output_dir": str(output),
        "mp4": str(mp4_path),
        "keyframes": keyframes,
        "frame_count": frame_count,
        "width": width,
        "height": height,
        "fps": fps,
        "fingerprint": project_render_fingerprint(project),
        "probe": probe,
        "digest": digest(mp4_path),
        "reused": reused,
        "shots": [
            {
                "id": shot["id"],
                "duration": shot["duration"],
                **metadata[shot["id"]],
                "frames": shot_counts[shot["id"]],
                "mp4": str(shot_paths[shot["id"]]),
            }
            for shot in project["shots"]
        ],
    }
    contained_path(output, "previs_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
