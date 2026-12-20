"""Zero-cost local frame-by-frame post-production ops."""

from __future__ import annotations

import json
import subprocess
import shutil
import tempfile
from fractions import Fraction
from contextlib import closing
from itertools import islice
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from previs_studio.errors import PrevisError
from previs_studio.ffmpeg_util import (
    RgbStreamEncoder,
    probe_video,
    require_ffmpeg,
    require_ffprobe,
)
from previs_studio.paths import contained_path, require_safe_shot_id
from previs_studio.previs import _font, hex_to_rgb, interpolate_keyframes
from previs_studio.project import default_output_dir, load_project


def _roi_slice(shape: tuple[int, ...], roi: list[float] | None) -> tuple[slice, slice]:
    h, w = shape[:2]
    if not roi:
        return slice(0, h), slice(0, w)
    x, y, rw, rh = roi
    x0 = int(round(x * w))
    y0 = int(round(y * h))
    x1 = int(round((x + rw) * w))
    y1 = int(round((y + rh) * h))
    x0, x1 = max(0, min(w, x0)), max(0, min(w, x1))
    y0, y1 = max(0, min(h, y0)), max(0, min(h, y1))
    if x1 <= x0 or y1 <= y0:
        raise PrevisError(
            "Invalid ROI",
            f"ROI {roi} collapsed to an empty pixel region.",
            status=422,
            type_slug="invalid-roi",
        )
    return slice(y0, y1), slice(x0, x1)


def op_recolor_mask(
    frames: list[np.ndarray], op: dict[str, Any]
) -> tuple[list[np.ndarray], dict[str, Any]]:
    low = np.array(op["hsv_low"], dtype=np.uint8)
    high = np.array(op["hsv_high"], dtype=np.uint8)
    target = op["target_hsv"]
    preserve_value = bool(op.get("preserve_value", True))
    max_area = float(op.get("max_area_ratio", 0.25))
    protected = 0
    changed_total = 0
    pixel_total = 0
    out: list[np.ndarray] = []
    for frame in frames:
        bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, low, high)
        if op.get("roi"):
            roi_mask = np.zeros(mask.shape, dtype=np.uint8)
            ys, xs = _roi_slice(frame.shape, op["roi"])
            roi_mask[ys, xs] = 255
            mask = cv2.bitwise_and(mask, roi_mask)
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        for region in op.get("exclude", []):
            selection = mask[_roi_slice(frame.shape, region)]
            protected += int(np.count_nonzero(selection))
            selection[:] = 0
        sel = mask > 0
        hsv_out = hsv.copy()
        hsv_out[..., 0][sel] = int(target[0])
        hsv_out[..., 1][sel] = int(target[1])
        if not preserve_value:
            hsv_out[..., 2][sel] = int(target[2])
        bgr_out = cv2.cvtColor(hsv_out, cv2.COLOR_HSV2BGR)
        rgb_out = cv2.cvtColor(bgr_out, cv2.COLOR_BGR2RGB)
        rgb_out[~sel] = frame[~sel]
        # Count pixels whose RGB actually moved, so the self-check tracks visible change.
        delta = np.abs(rgb_out.astype(np.int16) - frame.astype(np.int16)).sum(axis=2)
        changed = delta > 12
        changed_total += int(changed.sum())
        pixel_total += int(changed.size)
        out.append(rgb_out)
    ratio = (changed_total / pixel_total) if pixel_total else 0.0
    spill = ratio > max_area
    report = {
        "id": op["id"],
        "type": "recolor_mask",
        "protected_pixels": protected,
        "changed_pixel_ratio": round(ratio, 6),
        "max_area_ratio": max_area,
        "spill_warning": spill,
        "self_check": "warn" if spill else "pass",
        "content_check": "warn" if not changed_total else "changed",
        "frames": len(frames),
        "hsv_low": op["hsv_low"],
        "hsv_high": op["hsv_high"],
        "target_hsv": op["target_hsv"],
        "roi": op.get("roi"),
    }
    return out, report


def op_patch_text(
    frames: list[np.ndarray], op: dict[str, Any]
) -> tuple[list[np.ndarray], dict[str, Any]]:
    text = str(op["text"])
    fill = hex_to_rgb(op.get("fill") or "#1B2744")
    color = hex_to_rgb(op.get("color") or "#F4EFE6")
    font_size = int(op.get("font_size") or 28)
    use_inpaint = bool(op.get("inpaint", True))
    patched = 0
    total = 0
    out: list[np.ndarray] = []
    for frame in frames:
        ys, xs = _roi_slice(frame.shape, op["roi"])
        original = frame[ys, xs]
        h, w = original.shape[:2]
        quad = op.get("quad")
        if quad:
            box = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
            corners = np.float32(quad) * np.float32([w-1, h-1])
            if not cv2.isContourConvex(corners) or cv2.contourArea(corners, oriented=True) < 4:
                raise PrevisError("Invalid sign corners", "Draw a clockwise convex quad from top left.", status=422)
            flat = cv2.warpPerspective(original, cv2.getPerspectiveTransform(corners, box), (w, h))
            local = {**op, "roi": [0, 0, 1, 1], "quad": None}
            patched_flat, detail = op_patch_text([flat], local)
            fitted = cv2.warpPerspective(patched_flat[0], cv2.getPerspectiveTransform(box, corners), (w, h))
            mask = cv2.fillConvexPoly(np.zeros((h,w), np.uint8), corners.round().astype(np.int32), 1)
            region = np.where(mask[:, :, None], fitted, original)
            patched_frame = frame.copy()
            patched_frame[ys, xs] = region
            out.append(patched_frame)
            patched += int(np.any(region != original, axis=2).sum())
            total += w*h
            fits = detail["fits"]
            continue
        if use_inpaint:
            # Treat the median sign colour as background. Keep its outside border untouched.
            gray = cv2.cvtColor(original, cv2.COLOR_RGB2GRAY)
            mask = (np.abs(gray.astype(float) - np.median(gray)) > 45).astype(
                np.uint8
            ) * 255
            mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
            margin = max(1, round(min(h, w) * 0.08))
            mask[:margin] = mask[-margin:] = 0
            mask[:, :margin] = mask[:, -margin:] = 0
            background = cv2.inpaint(original, mask, 3, cv2.INPAINT_TELEA)
            image = Image.fromarray(background)
        else:
            image = Image.new("RGB", (w, h), fill)
        draw = ImageDraw.Draw(image)
        for size in range(min(font_size, 2 * h), 0, -1):
            font = _font(size, bold=True)
            if isinstance(font, ImageFont.FreeTypeFont):
                font = font.font_variant(size=size)
            left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
            if right - left <= w * 0.9 and bottom - top <= h * 0.8:
                break
        fits = right - left <= w and bottom - top <= h and bool(text.strip())
        draw.text(
            ((w - right - left) / 2, (h - bottom - top) / 2),
            text,
            font=font,
            fill=color,
        )
        region = np.asarray(image)
        patched_frame = frame.copy()
        patched_frame[ys, xs] = region
        patched += int(np.any(region != original, axis=2).sum())
        total += int(region.shape[0] * region.shape[1])
        out.append(patched_frame)
    ratio = (patched / total) if total else 0.0
    report = {
        "id": op["id"],
        "type": "patch_text",
        "text": text,
        "roi": op["roi"],
        "patched_pixel_ratio": round(ratio, 6),
        "inpaint": use_inpaint,
        "fits": fits,
        "frames": len(frames),
        "self_check": "pass" if ratio > 0 and fits else "warn",
    }
    return out, report


def _template_from_roi(
    frame: np.ndarray, roi: list[float]
) -> tuple[np.ndarray, tuple[int, int]]:
    ys, xs = _roi_slice(frame.shape, roi)
    tmpl = frame[ys, xs].copy()
    return tmpl, (xs.start, ys.start)


def _match(frame, template):
    """Reject textureless, occluded or duplicated targets instead of guessing."""
    tmpl = cv2.cvtColor(template, cv2.COLOR_RGB2GRAY)
    if tmpl.std() < 4:
        return 0.0, (0, 0)
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    result = cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (x, y) = cv2.minMaxLoc(result)
    h, w = tmpl.shape
    result[
        max(0, y - h // 2) : y + h // 2 + 1, max(0, x - w // 2) : x + w // 2 + 1
    ] = -1
    if peak - result.max() < 0.05:
        return 0.0, (x, y)
    return peak, (x, y)


def _portal(frame, cx, cy, radius, t, color, roi=None):
    """A rotating logarithmic tunnel, clipped to an optional moving aperture."""
    h, w = frame.shape[:2]
    growth = min(1.0, t / 0.86)
    r = radius * (0.08 + 0.92 * growth**2 * (3 - 2 * growth))
    if roi:
        r = min(r, min(w * roi[2], h * roi[3]) * 0.385)
    r = max(1.0, r)
    half = int(np.ceil(1.29 * r))
    x0, x1 = max(0, round(cx)-half), min(w, round(cx)+half)
    y0, y1 = max(0, round(cy)-half), min(h, round(cy)+half)
    if roi:
        rw, rh = roi[2]*w, roi[3]*h
        x0, x1 = max(x0, round(cx-rw/2)), min(x1, round(cx+rw/2))
        y0, y1 = max(y0, round(cy-rh/2)), min(y1, round(cy+rh/2))
        if x0 >= x1 or y0 >= y1:
            return frame
    # Evaluate the radiance map at a bounded resolution even on 4K plates.
    nx, ny = min(768, x1-x0), min(768, y1-y0)
    x = ((np.linspace(x0, x1-1, nx, dtype=np.float32) - cx) / r)[None, :]
    y = ((np.linspace(y0, y1-1, ny, dtype=np.float32) - cy) / r)[:, None]
    d = np.hypot(x, y)
    a = np.arctan2(y, x)
    phase = a + 1.25 * np.log(d + 0.045) - t*1.7
    swirl = np.cos(phase*5 + 0.7*np.sin(3*a - t*4 + 10*d))
    veins = (0.5 + 0.5*np.cos(phase*39 + 3*swirl + 5*np.sin(phase*7 + t)))**5
    waves = np.cos(5*a - 4*t) + 0.48*np.sin(13*a + 3*t)
    rim = d - 0.96 - 0.014*waves
    sparks = (0.5 + 0.5*np.cos(79*a + t*6 + d*7))**20
    arcs = (0.5 + 0.5*np.cos(6*a - 3*t + d*12))**4
    light = (
        1.7*np.exp(-np.square(rim / 0.017))
        + 0.75*np.exp(-np.square(rim / 0.094))
        + 0.55*np.exp(-np.square((d-0.87) / 0.008))
        + (1.2*sparks + arcs)*np.exp(-np.square(rim / 0.155))
        + 0.95*arcs*np.exp(-np.square((d-1.08) / 0.012))
    )
    tunnel = np.clip((1-d)*18, 0, 1)
    radiance = (0.16 + (swirl+1)*0.15 + veins*0.4)*tunnel*d + light
    tint = np.array(color, np.float32)
    rgb = (radiance[...,None]*tint + tunnel[...,None]*np.float32([3,5,31])
           + np.maximum(light[...,None]-0.95, 0)*175)
    layer = np.dstack((rgb, tunnel))
    if layer.shape[:2] != (y1-y0, x1-x0):
        layer = cv2.resize(layer, (x1-x0, y1-y0))
    result = frame.copy()
    pixels = result[y0:y1,x0:x1]
    pixels[:] = np.clip(pixels*(1-layer[:,:,3:]) + layer[:,:,:3], 0, 255).round()
    return result


def _beams(frame, origins, color, u):
    """Staggered upward signals with travelling heads and persistent cores."""
    h, w = frame.shape[:2]
    result = frame.copy()
    reach = max(12, round(h*0.17))
    tint = np.array(color, np.float32)
    for index, (fx, fy) in enumerate(origins):
        phase = u - index*0.66/max(1, len(origins)-1)
        if phase <= 0:
            continue
        cx, cy = fx*w, fy*h
        x0, x1 = max(0, round(cx)-reach), min(w, round(cx)+reach+1)
        y1 = min(h, round(cy)+reach)
        x = (np.arange(x0, x1, dtype=np.float32)[None,:]-cx)/h
        y = (cy-np.arange(y1, dtype=np.float32)[:,None])/h
        head = min(1.2, phase*5)
        shaft = np.clip(y*h+1, 0, 1)*np.clip((head-y)*h, 0, 1)
        dist = np.abs(x)
        core = shaft*np.exp(-np.square(dist/0.0035))
        fog = shaft*np.exp(-dist/(0.012+0.024*np.maximum(y, 0)))
        flare = np.exp(-np.hypot(x, y)*52) + np.exp(-np.hypot(x, y-head)*54)
        streak = np.exp(-dist*22 - np.abs(y)*310)
        bright = core + 0.7*fog + 1.6*flare + 0.68*streak
        pixels = result[:y1,x0:x1]
        pixels[:] = np.clip(pixels + bright[..., None]*tint
                            + np.maximum(bright[..., None]-0.85, 0)*210, 0, 255).round()
    return result


def op_tracked_overlay(
    frames: list[np.ndarray],
    op: dict[str, Any],
    *,
    fps: float = 24.0,
    offset: int = 0,
    reference: np.ndarray | None = None,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    mode = op.get("mode") or (
        "template" if op.get("roi") and not op.get("keyframes") else "keyframed"
    )
    overlay = op.get("overlay") or "glow"
    color = hex_to_rgb(op.get("color") or ("#138AFF" if overlay == "portal" else "#7CFFB2"))
    radius = float(op.get("radius") or 18)
    confidences: list[float] = []
    centers: list[tuple[float, float]] = []
    template = None
    if mode == "template":
        if not op.get("roi"):
            raise PrevisError(
                "tracked_overlay needs roi",
                "Template tracking requires roi on the first frame.",
                status=422,
                type_slug="invalid-op",
            )
        template, _ = _template_from_roi(
            reference if reference is not None else frames[0], op["roi"]
        )
        if template.size == 0:
            raise PrevisError(
                "Empty template",
                "Template ROI produced an empty crop.",
                status=422,
                type_slug="invalid-roi",
            )

    out: list[np.ndarray] = []
    h, w = frames[0].shape[:2]
    for index, frame in enumerate(frames):
        t = (offset + index) / max(fps, 1e-6)
        confidence = 1.0
        if mode == "template" and template is not None:
            confidence, (x, y) = _match(frame, template)
            cx, cy = x + template.shape[1] / 2, y + template.shape[0] / 2
        else:
            pose = interpolate_keyframes(op.get("keyframes"), t)
            # If keyframes omit times spanning the shot, fall back to normalized x/y.
            cx = float(pose["x"]) * w if pose["x"] <= 1.5 else float(pose["x"])
            cy = float(pose["y"]) * h if pose["y"] <= 1.5 else float(pose["y"])
        confidences.append(confidence)
        if confidence < 0.65 or not (0 <= cx < w and 0 <= cy < h):
            out.append(frame)
            continue
        centers.append((cx, cy))
        if overlay == "portal":
            span = op.get("roi")
            if span and mode == "keyframed" and not op.get("keyframes"):
                cx, cy = w*(span[0]+span[2]/2), h*(span[1]+span[3]/2)
                centers[-1] = (cx, cy)
            size = op.get("radius", min(w*span[2], h*span[3])*0.385 if span else h*0.18)
            out.append(_portal(frame, cx, cy, size, t, color, span))
            continue
        image = Image.fromarray(frame).convert("RGBA")
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(glow)
        r = radius
        if overlay == "ring":
            draw.ellipse(
                [cx - r, cy - r, cx + r, cy + r], outline=color + (230,), width=3
            )
        elif overlay == "crosshair":
            draw.line([(cx - r, cy), (cx + r, cy)], fill=color + (230,), width=2)
            draw.line([(cx, cy - r), (cx, cy + r)], fill=color + (230,), width=2)
        else:
            for i, alpha in ((2.2, 40), (1.5, 80), (1.0, 140), (0.45, 220)):
                rr = r * i
                draw.ellipse(
                    [cx - rr, cy - rr, cx + rr, cy + rr], fill=color + (alpha,)
                )
        composed = Image.alpha_composite(image, glow).convert("RGB")
        out.append(np.asarray(composed))

    mean_conf = float(sum(confidences) / len(confidences)) if confidences else 0.0
    report = {
        "id": op["id"],
        "type": "tracked_overlay",
        "track_mode": mode,
        "overlay": overlay,
        "mean_confidence": round(mean_conf, 4),
        "frames": len(frames),
        "centers": [
            {"x": round(x, 2), "y": round(y, 2)}
            for x, y in centers[:: max(1, len(centers) // 8)]
        ],
        "self_check": "pass" if len(centers) == len(frames) else "warn",
        "skipped_frames": len(frames) - len(centers),
    }
    return out, report


def _ken_burns(frame: np.ndarray, u: float, zoom_to: float) -> np.ndarray:
    h, w = frame.shape[:2]
    zoom = 1.0 + (zoom_to - 1.0) * u
    nw, nh = int(w / zoom), int(h / zoom)
    x0 = int((w - nw) * (0.5 + 0.08 * u))
    y0 = int((h - nh) * (0.5 - 0.04 * u))
    x0 = max(0, min(w - nw, x0))
    y0 = max(0, min(h - nh, y0))
    crop = frame[y0 : y0 + nh, x0 : x0 + nw]
    resized = cv2.resize(crop, (w, h), interpolation=cv2.INTER_LINEAR)
    return resized


def _particles(frame: np.ndarray, t: float, color: tuple[int, int, int]) -> np.ndarray:
    image = Image.fromarray(frame).convert("RGBA")
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = image.size
    rng = np.random.default_rng(int(t * 1000) + 3)
    for _ in range(18):
        x = int(rng.integers(0, w))
        y = int((rng.random() * h + t * 30) % h)
        r = int(rng.integers(1, 3))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color + (140,))
    return np.asarray(Image.alpha_composite(image, overlay).convert("RGB"))


def op_extend_shot(
    frames: list[np.ndarray],
    op: dict[str, Any],
    *,
    fps: float,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    report = {}
    return frames + list(
        _extend(iter(frames), op, fps, report, passthrough=False)
    ), report


def _extend(frames, op, fps, report, passthrough=True):
    last = None
    for last in frames:
        if passthrough:
            yield last
    if last is None:
        return
    seconds = float(op["seconds"])
    mode = op.get("mode") or "pan_zoom"
    zoom_to = float(op.get("zoom_to") or 1.12)
    overlay = op.get("overlay") or "none"
    extra = max(1, int(round(seconds * fps)))

    for i in range(extra):
        u = (i + 1) / extra
        base = last
        if overlay == "beams":
            origins = op.get("origins") or [(0.26,0.78), (0.5,0.68), (0.74,0.78)]
            base = _beams(last, origins, hex_to_rgb(op.get("color") or "#30DFFF"), u)
        if mode == "hold":
            frame = base.copy()
        else:
            frame = _ken_burns(base, u, zoom_to)
        if overlay == "particles":
            frame = _particles(frame, i / fps, (255, 214, 140))
        elif overlay == "glow":
            frame = _particles(frame, i / fps, (124, 255, 178))
        yield frame
    report.update(
        {
            "id": op["id"],
            "type": "extend_shot",
            "mode": mode,
            "added_frames": extra,
            "added_seconds": round(extra / fps, 3),
            "requested_seconds": seconds,
            "overlay": overlay,
            "self_check": "pass",
        }
    )


OPS = {
    "recolor_mask": op_recolor_mask,
    "patch_text": op_patch_text,
    "tracked_overlay": op_tracked_overlay,
}


def resample_frames(
    frames: list[np.ndarray], source_fps: float, target_fps: float
) -> list[np.ndarray]:
    if not frames:
        return frames
    if source_fps <= 0 or abs(source_fps - target_fps) < 1e-3:
        return frames
    duration = len(frames) / source_fps
    count = max(1, int(round(duration * target_fps)))
    resampled: list[np.ndarray] = []
    last_index = len(frames) - 1
    for index in range(count):
        source_index = min(last_index, int(index * source_fps / target_fps))
        resampled.append(frames[source_index])
    return resampled


def _resolve_source(project: dict[str, Any], project_path: Path, output: Path) -> Path:
    source = (project.get("post") or {}).get("source") or "previs"
    if source in {"previs", "output/previs.mp4"}:
        candidate = contained_path(output, "previs.mp4")
        from previs_studio.pack import _ensure_previs

        _ensure_previs(project_path, project, output)
        return candidate
    path = Path(source)
    if not path.is_absolute():
        path = (project_path.parent / path).resolve()
    if not path.is_file():
        raise PrevisError(
            "Post source missing",
            f"Could not find post.source video at {path}",
            status=404,
            type_slug="not-found",
            instance=str(path),
        )
    return path


def apply_post_ops(
    project_path: str | Path,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    project_path = Path(project_path)
    project = load_project(project_path)
    output = Path(out_dir) if out_dir else default_output_dir(project_path)
    output.mkdir(parents=True, exist_ok=True)
    source = _resolve_source(project, project_path, output)
    width, height, fps = (project["output"][key] for key in ("width", "height", "fps"))
    options = dict(width=width, height=height, fps=fps)
    source_fps, audio = _streams(source)
    ops = [
        op
        for op in (project.get("post") or {}).get("ops", [])
        if op.get("enabled", True)
    ]
    reports = [{"shot": op.get("shot") or project["shots"][-1]["id"]} for op in ops]
    shots = []
    dest = contained_path(output, "post.mp4")
    report_path = contained_path(output, "post_report.json")
    with tempfile.TemporaryDirectory(dir=output) as directory:
        stage = Path(directory)
        movie = stage / "post.mp4"
        files = [(movie, dest)]
        cursor = 0
        with (
            closing(_decode(source, **options)) as frames,
            RgbStreamEncoder(movie, **options) as full,
        ):
            for number, shot in enumerate(project["shots"]):
                sid = require_safe_shot_id(shot["id"])
                length = max(1, round(shot["duration"] * fps))
                # Preserve surplus source material on the final shot.
                segment = (
                    frames
                    if number == len(project["shots"]) - 1
                    else islice(frames, length)
                )
                counter = [0]
                current = []
                stream = _count(segment, counter, current)
                for op, report in zip(ops, reports):
                    if report["shot"] == sid:
                        if op["type"] == "extend_shot":
                            stream = _extend(stream, op, fps, report)
                        else:
                            stream = _transform(stream, op, fps, report, shot["duration"])
                path = contained_path(output, "post_shots", sid + ".mp4")
                still = contained_path(output, "post_keyframes", sid + ".png")
                comparison = contained_path(
                    output, "post_keyframes", sid + ".compare.png"
                )
                compare = stage / f"{number}.compare.png"
                video, png = stage / f"{number}.mp4", stage / f"{number}.png"
                with RgbStreamEncoder(video, **options) as encoder:
                    for index, frame in enumerate(stream):
                        full.write(frame)
                        encoder.write(frame)
                        if index <= length // 2 and index < counter[0]:
                            original, thumbnail, sample = current[0], frame, index
                    if not encoder.count:
                        raise PrevisError(
                            "Missing frames",
                            f"No source frames for {sid}",
                            status=422,
                            type_slug="empty-video",
                        )
                    Image.fromarray(thumbnail).save(png)
                    diff = cv2.convertScaleAbs(
                        cv2.absdiff(original, thumbnail), alpha=4
                    )
                    Image.fromarray(np.hstack((original, thumbnail, diff))).save(
                        compare
                    )
                if audio:
                    _mux(video, source, stage, cursor, counter[0], encoder.count, fps)
                cursor += counter[0]
                files.extend([(video, path), (png, still), (compare, comparison)])
                shots.append(
                    dict(
                        id=sid,
                        frames=encoder.count,
                        source_frames=counter[0],
                        mp4=str(path),
                        keyframe=str(still),
                        comparison=str(comparison),
                        sample_frame=sample,
                    )
                )
        if audio:
            _mux(
                movie,
                stage / "audio.pcm",
                stage,
                0,
                full.count,
                full.count,
                fps,
                raw=True,
            )
        if (
            any(dst == source.resolve() for _, dst in files)
            or source.resolve() == report_path
        ):
            raise PrevisError(
                "Source conflict",
                "Choose a source outside post outputs.",
                status=422,
                type_slug="invalid-op",
            )
        if any("type" not in r for r in reports):
            raise PrevisError(
                "Unknown post shot",
                "Check op shot IDs",
                status=422,
                type_slug="invalid-op",
            )
        probe = probe_video(movie)
        probe["path"] = str(dest)
        for entry in reports:
            entry["visual_review"] = "required"
            if (
                entry.get("zero_change_frames")
                or entry.get("skipped_frames")
                or entry.get("ocr") == "mismatch"
            ):
                entry["content_check"] = "warn"
            else:
                entry.setdefault("content_check", "unverified")
            entry.setdefault("review_reasons", ["inspect_extension"])
        warnings = [r for r in reports if r.get("self_check") == "warn"]
        result = dict(
            ok=True,
            visual_review="required",
            content_warnings=[r["id"] for r in reports if r["content_check"] == "warn"],
            source=str(source),
            source_fps=source_fps,
            fps=fps,
            audio=audio,
            mp4=str(dest),
            probe=probe,
            ops=reports,
            spill_warnings=[r for r in reports if r.get("spill_warning")],
            op_warnings=warnings,
            self_check="warn" if warnings else "pass",
            shots=shots,
            frame_count=full.count,
        )
        manifest = stage / "post_report.json"
        manifest.write_text(json.dumps(result, indent=2), encoding="utf-8")
        report_path.unlink(missing_ok=True)
        for tmp, target in files + [(manifest, report_path)]:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp.replace(target)
        return result


def _count(frames, counter, current):
    for frame in frames:
        current[:] = [frame]
        counter[0] += 1
        yield frame


def _ocr(image, text):
    """Optional first-hit English transcription. Never infer a match from a painted box."""
    command = shutil.which("tesseract")
    if not command or not text.isascii():
        return "unavailable"
    enlarged = cv2.resize(image, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    data = cv2.imencode(".png", cv2.cvtColor(enlarged, cv2.COLOR_RGB2GRAY))[1]
    try:
        result = subprocess.run(
            [command, "stdin", "stdout", "--psm", "7"],
            input=data.tobytes(),
            timeout=5,
            capture_output=True,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable"
    if result.returncode:
        return "unavailable"
    return (
        "matched"
        if result.stdout.decode(errors="replace").strip() == text
        else "mismatch"
    )


def _transform(frames, op, fps, report, duration=None):
    reference = None
    totals = {}
    centers = []
    warn = spill = False
    reasons = set()
    skipped = misses = 0
    track = op.get("track", False) and op["type"] in {"recolor_mask", "patch_text"}
    if track and not op.get("roi"):
        raise PrevisError(
            "Missing ROI",
            "Tracked repair requires a first-frame ROI.",
            status=422,
            type_slug="invalid-op",
        )
    for count, frame in enumerate(frames, 1):
        active = op
        if "roi_end" in op and duration:
            u = min(1, (count - 1) / (fps * duration))
            blend = u*u*(3 - 2*u)
            active = dict(op, roi=[a + (b-a)*blend for a,b in zip(op["roi"], op["roi_end"])])
        if op["type"] == "tracked_overlay":
            if reference is None:
                reference = frame
            out, detail = op_tracked_overlay(
                [frame], op, fps=fps, offset=count - 1, reference=reference
            )
            skipped += detail["skipped_frames"]
            if len(centers) < 8:
                centers.extend(detail["centers"])
            reasons.add("inspect_alignment")
        else:
            if track:
                if reference is None:
                    reference, _ = _template_from_roi(frame, op["roi"])
                score, (x, y) = _match(frame, reference)
                report["min_confidence"] = round(
                    min(score, report.get("min_confidence", 1.0)), 4
                )
                if score < 0.65:
                    skipped += 1
                    reasons.add("lost_or_ambiguous_target")
                    warn = True
                    report.update(
                        id=op["id"],
                        type=op["type"],
                        roi=op["roi"],
                        frames=count,
                        skipped_frames=skipped,
                        self_check="warn",
                        review_reasons=sorted(reasons),
                    )
                    for key, total in totals.items():
                        report[key] = round(total / count, 6)
                    yield frame
                    continue
                h, w = frame.shape[:2]
                active = dict(
                    op,
                    roi=[x / w, y / h, reference.shape[1] / w, reference.shape[0] / h],
                )
            out, detail = OPS[op["type"]]([frame], active)
            if op["type"] == "patch_text":
                reasons.add("inspect_border_and_perspective")
                if "ocr" not in report:
                    report["ocr"] = _ocr(
                        out[0][_roi_slice(frame.shape, active["roi"])], op["text"]
                    )
                if report["ocr"] != "matched":
                    reasons.add("ocr_" + report["ocr"])
                if not detail["fits"]:
                    reasons.add("text_overflow")
                if not detail["patched_pixel_ratio"]:
                    reasons.add("unchanged_patch")
            else:
                detail["protected_pixels"] += report.get("protected_pixels", 0)
                reasons.add("inspect_mask_edges")
                if not detail["changed_pixel_ratio"]:
                    misses += 1
                    reasons.add("no_visible_change")
                spill |= detail["spill_warning"]
                if spill:
                    reasons.add("area_threshold_exceeded")
            detail["roi"] = op.get("roi")
        report.update(detail)
        if skipped:
            reasons.add("lost_or_ambiguous_target")
        warn |= detail["self_check"] == "warn"
        for key in ("changed_pixel_ratio", "patched_pixel_ratio", "mean_confidence"):
            if key in detail:
                totals[key] = totals.get(key, 0) + detail[key]
        for key, total in totals.items():
            report[key] = round(total / count, 6)
        if centers:
            report["centers"] = centers
        if op["type"] == "recolor_mask":
            report.update(spill_warning=spill, zero_change_frames=misses)
        report.update(
            frames=count,
            skipped_frames=skipped,
            review_reasons=sorted(reasons),
            self_check="warn" if warn else "pass",
        )
        yield out[0]


def _run(command, **kwargs):
    result = subprocess.run(command, stderr=subprocess.PIPE, check=False, **kwargs)
    if result.returncode:
        raise PrevisError(
            "Media conversion failed",
            result.stderr.decode(errors="replace")[-1000:],
            status=422,
            type_slug="invalid-media",
        )
    return result.stdout


def _streams(path):
    raw = _run(
        [
            require_ffprobe(),
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,avg_frame_rate,r_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        stdout=subprocess.PIPE,
    )
    streams = json.loads(raw)["streams"]
    for s in streams:
        if s["codec_type"] == "video":
            for key in ("avg_frame_rate", "r_frame_rate"):
                try:
                    return float(Fraction(s[key])), any(
                        t["codec_type"] == "audio" for t in streams
                    )
                except (KeyError, ZeroDivisionError, ValueError):
                    continue
    raise PrevisError(
        "Cannot open video", str(path), status=422, type_slug="invalid-media"
    )


def _decode(source, width, height, fps) -> Iterator[np.ndarray]:
    filters = f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    cmd = [
        require_ffmpeg(),
        "-v",
        "error",
        "-xerror",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-vf",
        filters,
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    size = width * height * 3
    with (
        tempfile.TemporaryFile() as errors,
        subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors) as proc,
    ):
        try:
            while data := proc.stdout.read(size):
                if len(data) != size:
                    raise PrevisError(
                        "Short frame",
                        str(source),
                        status=422,
                        type_slug="invalid-media",
                    )
                yield np.frombuffer(data, np.uint8).reshape(height, width, 3)
            if proc.wait():
                errors.seek(0)
                raise PrevisError(
                    "Video decoding failed",
                    errors.read(1000).decode(errors="replace"),
                    status=422,
                    type_slug="invalid-media",
                )
        finally:
            if proc.poll() is None:
                proc.kill()


def _mux(video, source, stage, start, original, total, fps, raw=False):
    # Append each trimmed and padded shot to a PCM spool to avoid AAC priming gaps.
    ff = [require_ffmpeg(), "-v", "error", "-y"]
    fmt = ["-f", "s16le", "-ar", "48000", "-ac", "2"]
    if not raw:
        part = stage / "part.pcm"
        filters = f"atrim=duration={original / fps},asetpts=PTS-STARTPTS,apad"
        _run(
            ff
            + [
                "-ss",
                str(start / fps),
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-af",
                filters,
                "-t",
                str(total / fps),
                *fmt,
                str(part),
            ]
        )
        size = 4 * round(total / fps * 48000)
        with part.open("r+b") as clip, (stage / "audio.pcm").open("ab") as mix:
            clip.truncate(size)
            while block := clip.read(65536):
                mix.write(block)
        source = part
    tmp = stage / "mux.mp4"
    _run(
        ff
        + [
            "-i",
            str(video),
            *fmt,
            "-i",
            str(source),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
    )
    tmp.replace(video)
