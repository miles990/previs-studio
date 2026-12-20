"""Zero-cost local frame-by-frame post-production ops."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from previs_studio.errors import PrevisError
from previs_studio.ffmpeg_util import encode_rgb_frames, probe_video
from previs_studio.paths import contained_path, require_safe_shot_id
from previs_studio.previs import _font, hex_to_rgb, interpolate_keyframes, render_previs
from previs_studio.project import default_output_dir, load_project


def _read_video(path: Path) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise PrevisError(
            "Cannot open video",
            f"OpenCV could not open {path}",
            status=404,
            type_slug="not-found",
            instance=str(path),
        )
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    frames: list[np.ndarray] = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    cap.release()
    if not frames:
        raise PrevisError(
            "Empty video",
            f"No frames decoded from {path}",
            status=422,
            type_slug="empty-video",
            instance=str(path),
        )
    return frames, fps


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


def op_recolor_mask(frames: list[np.ndarray], op: dict[str, Any]) -> tuple[list[np.ndarray], dict[str, Any]]:
    low = np.array(op["hsv_low"], dtype=np.uint8)
    high = np.array(op["hsv_high"], dtype=np.uint8)
    target = op["target_hsv"]
    preserve_value = bool(op.get("preserve_value", True))
    max_area = float(op.get("max_area_ratio", 0.25))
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
        sel = mask > 0
        hsv_out = hsv.copy()
        hsv_out[..., 0][sel] = int(target[0])
        hsv_out[..., 1][sel] = int(target[1])
        if not preserve_value:
            hsv_out[..., 2][sel] = int(target[2])
        bgr_out = cv2.cvtColor(hsv_out, cv2.COLOR_HSV2BGR)
        rgb_out = cv2.cvtColor(bgr_out, cv2.COLOR_BGR2RGB)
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
        "changed_pixel_ratio": round(ratio, 6),
        "max_area_ratio": max_area,
        "spill_warning": spill,
        "self_check": "warn" if spill else "pass",
        "frames": len(frames),
        "hsv_low": op["hsv_low"],
        "hsv_high": op["hsv_high"],
        "target_hsv": op["target_hsv"],
        "roi": op.get("roi"),
    }
    return out, report


def op_patch_text(frames: list[np.ndarray], op: dict[str, Any]) -> tuple[list[np.ndarray], dict[str, Any]]:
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
        work = frame.copy()
        if use_inpaint:
            mask = np.zeros(frame.shape[:2], dtype=np.uint8)
            mask[ys, xs] = 255
            bgr = cv2.cvtColor(work, cv2.COLOR_RGB2BGR)
            bgr = cv2.inpaint(bgr, mask, 3, cv2.INPAINT_TELEA)
            work = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(work)
        draw = ImageDraw.Draw(image)
        x0, x1 = xs.start, xs.stop
        y0, y1 = ys.start, ys.stop
        draw.rectangle([x0, y0, x1, y1], fill=fill)
        draw.text(
            ((x0 + x1) / 2, (y0 + y1) / 2),
            text,
            font=_font(font_size, bold=True),
            fill=color,
            anchor="mm",
        )
        patched_frame = np.asarray(image)
        region = patched_frame[ys, xs]
        original = frame[ys, xs]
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
        "frames": len(frames),
        "self_check": "pass" if ratio > 0 else "warn",
    }
    return out, report


def _template_from_roi(frame: np.ndarray, roi: list[float]) -> tuple[np.ndarray, tuple[int, int]]:
    ys, xs = _roi_slice(frame.shape, roi)
    tmpl = frame[ys, xs].copy()
    return tmpl, (xs.start, ys.start)


def op_tracked_overlay(
    frames: list[np.ndarray],
    op: dict[str, Any],
    *,
    fps: float = 24.0,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    mode = op.get("mode") or ("template" if op.get("roi") and not op.get("keyframes") else "keyframed")
    overlay = op.get("overlay") or "glow"
    color = hex_to_rgb(op.get("color") or "#7CFFB2")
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
        template, _ = _template_from_roi(frames[0], op["roi"])
        if template.size == 0:
            raise PrevisError("Empty template", "Template ROI produced an empty crop.", status=422, type_slug="invalid-roi")

    out: list[np.ndarray] = []
    h, w = frames[0].shape[:2]
    for index, frame in enumerate(frames):
        t = index / max(fps, 1e-6)
        confidence = 1.0
        if mode == "template" and template is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
            tmpl = cv2.cvtColor(template, cv2.COLOR_RGB2GRAY)
            if gray.shape[0] < tmpl.shape[0] or gray.shape[1] < tmpl.shape[1]:
                cx, cy = w / 2, h / 2
                confidence = 0.0
            else:
                result = cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, max_loc = cv2.minMaxLoc(result)
                confidence = float(max_val)
                cx = max_loc[0] + tmpl.shape[1] / 2
                cy = max_loc[1] + tmpl.shape[0] / 2
        else:
            pose = interpolate_keyframes(op.get("keyframes"), t)
            # If keyframes omit times spanning the shot, fall back to normalized x/y.
            cx = float(pose["x"]) * w if pose["x"] <= 1.5 else float(pose["x"])
            cy = float(pose["y"]) * h if pose["y"] <= 1.5 else float(pose["y"])
        confidences.append(confidence)
        centers.append((cx, cy))
        image = Image.fromarray(frame).convert("RGBA")
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(glow)
        r = radius
        if overlay == "ring":
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color + (230,), width=3)
        elif overlay == "crosshair":
            draw.line([(cx - r, cy), (cx + r, cy)], fill=color + (230,), width=2)
            draw.line([(cx, cy - r), (cx, cy + r)], fill=color + (230,), width=2)
        else:
            for i, alpha in ((2.2, 40), (1.5, 80), (1.0, 140), (0.45, 220)):
                rr = r * i
                draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=color + (alpha,))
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
        "centers": [{"x": round(x, 2), "y": round(y, 2)} for x, y in centers[:: max(1, len(centers) // 8)]],
        "self_check": "pass" if (mode != "template" or mean_conf >= 0.35) else "warn",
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
    seconds = float(op["seconds"])
    mode = op.get("mode") or "pan_zoom"
    zoom_to = float(op.get("zoom_to") or 1.12)
    overlay = op.get("overlay") or "none"
    extra = max(1, int(round(seconds * fps)))
    last = frames[-1]
    added: list[np.ndarray] = []
    for i in range(extra):
        u = (i + 1) / extra
        if mode == "hold":
            frame = last.copy()
        else:
            frame = _ken_burns(last, u, zoom_to)
        if overlay == "particles":
            frame = _particles(frame, i / fps, (255, 214, 140))
        elif overlay == "glow":
            frame = _particles(frame, i / fps, (124, 255, 178))
        added.append(frame)
    report = {
        "id": op["id"],
        "type": "extend_shot",
        "mode": mode,
        "added_frames": extra,
        "added_seconds": round(extra / fps, 3),
        "requested_seconds": seconds,
        "overlay": overlay,
        "self_check": "pass",
    }
    return frames + added, report


OPS = {
    "recolor_mask": op_recolor_mask,
    "patch_text": op_patch_text,
    "tracked_overlay": op_tracked_overlay,
}


def resample_frames(frames: list[np.ndarray], source_fps: float, target_fps: float) -> list[np.ndarray]:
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


def _split_shots(frames: list[np.ndarray], project: dict[str, Any], fps: float) -> dict[str, list[np.ndarray]]:
    shots: dict[str, list[np.ndarray]] = {}
    cursor = 0
    for shot in project["shots"]:
        count = max(1, int(round(float(shot["duration"]) * fps)))
        shots[require_safe_shot_id(shot["id"])] = frames[cursor : cursor + count]
        cursor += count
    if cursor < len(frames) and project["shots"]:
        # Keep leftover frames on the last shot (container padding).
        last_id = require_safe_shot_id(project["shots"][-1]["id"])
        shots[last_id] = shots[last_id] + frames[cursor:]
    return shots


def _resolve_source(project: dict[str, Any], project_path: Path, output: Path) -> Path:
    source = (project.get("post") or {}).get("source") or "previs"
    if source in {"previs", "output/previs.mp4"}:
        candidate = contained_path(output, "previs.mp4")
        if not candidate.is_file():
            render_previs(project_path, output)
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
    frames, source_fps = _read_video(source)
    project_fps = float(project["output"]["fps"])
    frames = resample_frames(frames, source_fps, project_fps)
    fps = project_fps
    shot_frames = _split_shots(frames, project, fps)
    reports: list[dict[str, Any]] = []
    ops = [op for op in (project.get("post") or {}).get("ops") or [] if op.get("enabled", True)]

    for op in ops:
        op_type = op["type"]
        shot_id = require_safe_shot_id(op.get("shot") or project["shots"][-1]["id"])
        if shot_id not in shot_frames or not shot_frames[shot_id]:
            raise PrevisError(
                "Post op shot missing frames",
                f"Op {op['id']} targets shot {shot_id} but no frames were decoded.",
                status=422,
                type_slug="invalid-op",
            )
        current = shot_frames[shot_id]
        if op_type == "extend_shot":
            updated, report = op_extend_shot(current, op, fps=fps)
        elif op_type in OPS:
            if op_type == "tracked_overlay":
                updated, report = op_tracked_overlay(current, op, fps=fps)
            else:
                updated, report = OPS[op_type](current, op)
        else:
            raise PrevisError(
                "Unknown post op",
                f"Unsupported op type {op_type}",
                status=422,
                type_slug="invalid-op",
            )
        report["shot"] = shot_id
        shot_frames[shot_id] = updated
        reports.append(report)

    assembled: list[np.ndarray] = []
    shot_outputs = []
    width = int(project["output"]["width"])
    height = int(project["output"]["height"])
    post_shot_dir = contained_path(output, "post_shots")
    post_shot_dir.mkdir(parents=True, exist_ok=True)
    key_dir = contained_path(output, "post_keyframes")
    key_dir.mkdir(parents=True, exist_ok=True)
    for shot in project["shots"]:
        shot_id = require_safe_shot_id(shot["id"])
        seq = shot_frames.get(shot_id) or []
        if not seq:
            continue
        assembled.extend(seq)
        shot_path = contained_path(output, "post_shots", f"{shot_id}.mp4")
        encode_rgb_frames(seq, shot_path, width=width, height=height, fps=fps)
        still = contained_path(output, "post_keyframes", f"{shot_id}.png")
        Image.fromarray(seq[min(len(seq) // 2, len(seq) - 1)]).save(still)
        shot_outputs.append({"id": shot_id, "frames": len(seq), "mp4": str(shot_path), "keyframe": str(still)})

    dest = contained_path(output, "post.mp4")
    encode_rgb_frames(assembled, dest, width=width, height=height, fps=fps)
    spill_warnings = [r for r in reports if r.get("spill_warning")]
    op_warnings = [r for r in reports if r.get("self_check") == "warn"]
    report = {
        "ok": True,
        "source": str(source),
        "source_fps": source_fps,
        "fps": fps,
        "mp4": str(dest),
        "probe": probe_video(dest),
        "ops": reports,
        "spill_warnings": spill_warnings,
        "op_warnings": op_warnings,
        "self_check": "warn" if spill_warnings or op_warnings else "pass",
        "shots": shot_outputs,
        "frame_count": len(assembled),
    }
    contained_path(output, "post_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
