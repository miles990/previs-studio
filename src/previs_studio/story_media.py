"""Storyboard compositing and sound. Images are embedded, narration is revision-aware."""

import base64
import functools
import io
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
from .sound import RATE
from .story_art import render


@functools.lru_cache(8)
def font(size):
    for path in (
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msjh.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def import_photo(path):
    with Image.open(path) as photo:
        if photo.width * photo.height > 36000000:
            raise ValueError("圖片超過 3600 萬像素，請先縮小。")
        photo = ImageOps.exif_transpose(photo).convert("RGB")
        photo.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
        data = io.BytesIO()
        photo.save(data, "JPEG", quality=94)
    return base64.b64encode(data.getvalue()).decode()


@functools.lru_cache(3)
def photo_stage(payload, w, h):
    photo = Image.open(io.BytesIO(base64.b64decode(payload, validate=True)))
    if photo.width * photo.height > 36000000:
        raise ValueError("圖片過大。")
    bg = ImageOps.fit(photo.convert("RGB"), (w, h)).filter(ImageFilter.GaussianBlur(26))
    fg = ImageOps.contain(photo.convert("RGB"), (w, h))
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return bg


def compose(project, shot, t):
    s = shot["story"]
    w, h = project["output"]["width"], project["output"]["height"]
    u = min(1, t / shot["duration"])
    if s.get("image"):
        base = photo_stage(s["image"], w, h)
        # A rostrum camera on the original still with an eased push and pan.
        travel = (1 - math.cos(math.pi * u)) / 2
        camera = s.get("camera", "auto")
        if camera == "locked":
            travel = 0.5
        elif camera == "pull" or (
            camera == "auto" and s["action"] in ("rest", "search")
        ):
            travel = 1 - travel
        k = max(0.75, s["zoom"]) * (1 + 0.14 * travel)
        dx, dy = w * (1 - 1 / k), h * (1 - 1 / k)
        left = dx * (0.25 + 0.5 * travel + s.get("x", 0))
        top = dy * 0.5
        image = base.transform(
            (w, h),
            Image.Transform.EXTENT,
            (left, top, left + w / k, top + h / k),
            Image.Resampling.BICUBIC,
            fillcolor="#17172D",
        )
        tint = {"warm": "#FCBB72", "tense": "#FC5065", "lonely": "#364FA9"}[s["mood"]]
        image = Image.blend(image, Image.new("RGB", (w, h), tint), 0.055)
    else:
        image = render(project, shot, t)
    if s.get("subtitles", True) and s["caption"].strip():
        pen = ImageDraw.Draw(image, "RGBA")
        size = max(10, round(min(w / 32, h / 18)))
        f = font(size)
        lines = [""]
        for ch in s["caption"].strip().replace("\n", " "):
            if pen.textlength(lines[-1] + ch, font=f) > 0.88 * w:
                lines.append("")
            lines[-1] += ch
        start = max(0, int(u * math.ceil(len(lines) / 2)) * 2)
        shown = lines[min(start, ((len(lines) - 1) // 2) * 2) :][:2]
        y = h - size * (1.1 + 1.23 * (len(shown) - 1))
        for line in shown:
            a = pen.textlength(line, font=f) / 2 + size * 0.55
            pen.rounded_rectangle(
                (w / 2 - a, y - size * 0.68, w / 2 + a, y + size * 0.68),
                radius=size * 0.3,
                fill=(7, 12, 26, 182),
            )
            pen.text((w / 2, y), line, anchor="mm", font=f, fill="white")
            y += 1.28 * size
    fade = min(1, t / 0.18 + 0.1, (shot["duration"] - t) / 0.18 + 0.1)
    if fade < 1:
        image = Image.blend(Image.new("RGB", (w, h), "#0A1028"), image, fade)
    return image


def melody(story, t, duration):
    notes = {
        "warm": [261.63, 329.63, 392, 493.88, 523.25],
        "lonely": [220, 261.63, 329.63, 392, 440],
        "tense": [196, 233.08, 293.66, 349.23, 392],
    }[story["mood"]]
    phase = t * 2 * np.pi
    y = 0.043 * np.sin(phase * notes[0] / 2) + 0.028 * np.sin(phase * notes[2] / 2)
    order = (
        [0, 2, 1, 3, 4, 2, 1, 3]
        if story["action"] != "discover"
        else [0, 1, 2, 4, 3, 2, 4, 4]
    )
    step = duration / 8
    for i, key in enumerate(order):
        dt = t - i * step
        if dt.max() < 0 or dt.min() > 2:
            continue
        dt = np.maximum(0, dt)
        freq = notes[key]
        y += (
            0.103
            * np.sin(dt * 2 * np.pi * freq)
            * (1 - np.exp(-80 * dt))
            * np.exp(-3.1 * dt)
        )
    return y * np.clip(np.minimum(t, duration - t) * 5, 0, 1)


def decode(path, seconds, tempo=1):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-vn",
        "-t",
        str(seconds),
        "-af",
        f"atempo={tempo}",
        "-ar",
        str(RATE),
        "-ac",
        "1",
        "-f",
        "s16le",
        "pipe:1",
    ]
    return subprocess.run(cmd, check=True, capture_output=True, timeout=60).stdout


def cue(label, raw, gain, **extra):
    return dict(
        label=label, pcm=base64.b64encode(raw).decode(), start=0, gain=gain, **extra
    )


def narrate(shot):
    text = shot["story"]["caption"].strip()
    if not text:
        return None
    if not shutil.which("say"):
        raise ValueError("此電腦沒有 macOS 旁白，請關閉旁白。")
    with tempfile.TemporaryDirectory() as directory:
        audio = Path(directory) / "voice.aiff"
        voice = "Meijia" if any("\u3400" <= c <= "\u9fff" for c in text) else "Samantha"
        subprocess.run(
            ["say", "-v", voice, "-r", "205", "-o", str(audio)],
            input=text,
            text=True,
            check=True,
            timeout=30,
            capture_output=True,
        )
        raw = decode(audio, 60)
        if not raw:
            raise ValueError("旁白沒有產生聲音，請檢查系統語音。")
        tempo = len(raw) / (2 * RATE * max(0.4, shot["duration"] - 0.25))
        if tempo > 1.75:
            raise ValueError(f"{shot['id']} 的台詞過長，請縮短文字或增加片長。")
        if tempo > 1:
            raw = decode(audio, shot["duration"] - 0.15, tempo)
        return {**cue("旁白", raw, 0.94), "start": 0.12}
