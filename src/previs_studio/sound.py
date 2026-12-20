"""Deterministic wind, servos and contact chime, generated in short blocks."""

from pathlib import Path
import tempfile
import subprocess
import wave
import base64
from .errors import PrevisError

import numpy as np
from .stage import contact

RATE = 24000


def score(project):
    fps = project["output"]["fps"]
    cursor = 0
    rng = np.random.default_rng(93)
    for shot in project["shots"]:
        start = round(cursor * RATE / fps)
        cursor += max(1, round(shot["duration"] * fps))
        n = round(cursor * RATE / fps) - start
        stage = shot.get("stage")
        tracks = []
        for item in shot.get("audio", []):
            try:
                pcm = np.frombuffer(base64.b64decode(item["pcm"], validate=True), dtype="<i2")
            except ValueError as exc:
                raise PrevisError("Invalid PCM", "Import audio again.", status=422) from exc
            tracks.append((round(item["start"]*RATE), pcm, item["gain"]))
        for j in range(0, n, RATE):
            i = np.arange(j, min(j + RATE, n))
            t = i / RATE
            y = np.zeros_like(t)
            if "story" in shot:
                from .story_media import melody
                y = melody(shot["story"],t,shot["duration"]) * (.34 if tracks else 1)
            elif stage is not None:
                a = stage.get("action", "repair")
                pitch = {"warm": 110, "tense": 123.47, "lonely": 82.41}[
                    stage.get("cut", "warm")
                ]
                phase = t * 2 * np.pi
                y += 0.038 * np.sin(phase * pitch) + 0.022 * np.sin(phase * pitch * 1.5)
                noise = rng.standard_normal(len(t))
                y += (
                    0.12
                    * np.convolve(noise, np.ones(48) / 48, "same")[: len(t)]
                    * (0.6 + 0.3 * np.sin(t * 2))
                )
                if a == "walk":
                    thump = t % (shot["duration"] / 12)
                    y += 0.17 * np.exp(-thump * 18) * np.sin(490 * thump)
                if a == "look":
                    y += 0.065 * np.exp(-18 * (t % 0.92)) * np.sin(phase * 247)
                if a == "repair":
                    dt = t - contact(shot)
                    y += (
                        0.047
                        * np.sin(phase * (275 + 60 * t))
                        * np.exp(-3 * (dt + 0.6) ** 2)
                    )
                    y += np.where(
                        dt >= 0,
                        0.18
                        * np.exp(-1.3 * np.maximum(dt, 0))
                        * (np.sin(phase * 880) + 0.6 * np.sin(phase * 1320))
                        + 0.11 * noise * np.exp(-58 * np.maximum(0, dt)),
                        0,
                    )
                if a == "hold":
                    y += 0.085 * np.sin(phase * 660) * np.exp(-2 * (t % 1.6))
                y *= np.minimum(1, np.minimum(i, n - i - 1) / 960)
            for onset, pcm, gain in tracks:
                lo = max(j, onset)
                hi = min(j+len(t), onset+len(pcm))
                if hi > lo:
                    y[lo-j:hi-j] += pcm[lo-onset:hi-onset] * (gain/32768)
            yield (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()


def mux(project, mp4_path):
    if not any("story" in s or "stage" in s or s.get("audio") for s in project["shots"]):
        return
    dest = Path(mp4_path)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        audio = Path(tmp) / "score.wav"
        movie = Path(tmp) / "movie.mp4"
        with wave.open(str(audio), "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            for block in score(project):
                out.writeframesraw(block)
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(dest),
                "-i",
                str(audio),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                str(movie),
            ],
            check=True,
        )
        movie.replace(dest)
