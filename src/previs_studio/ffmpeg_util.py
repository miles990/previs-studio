"""ffmpeg/ffprobe helpers. previs-studio never talks to paid video APIs."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

import numpy as np

from previs_studio.errors import PrevisError


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise PrevisError(
            "ffmpeg not found",
            "ffmpeg is required on PATH for previs rendering and post-production.",
            status=500,
            type_slug="missing-ffmpeg",
        )
    return path


def require_ffprobe() -> str:
    path = shutil.which("ffprobe")
    if not path:
        raise PrevisError(
            "ffprobe not found",
            "ffprobe is required on PATH to inspect rendered media.",
            status=500,
            type_slug="missing-ffmpeg",
        )
    return path


class RgbStreamEncoder:
    """Incremental raw-RGB → H.264 writer so callers need not buffer a whole timeline."""

    def __init__(self, dest: str | Path, *, width: int, height: int, fps: float) -> None:
        require_ffmpeg()
        self.dest_path = Path(dest)
        self.dest_path.parent.mkdir(parents=True, exist_ok=True)
        self.width = width
        self.height = height
        self.count = 0
        cmd = [
            "ffmpeg",
            "-v", "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(self.dest_path),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._closed = False

    def write(self, frame: np.ndarray) -> None:
        if self._closed or self.proc.stdin is None:
            raise PrevisError("Encoder closed", "Cannot write to a closed ffmpeg encoder.", status=500, type_slug="encode-error")
        rgb = np.ascontiguousarray(frame, dtype=np.uint8)
        if rgb.shape[0] != self.height or rgb.shape[1] != self.width:
            raise PrevisError(
                "Frame size mismatch",
                f"Expected {self.width}x{self.height}, got {rgb.shape[1]}x{rgb.shape[0]}",
                status=500,
                type_slug="encode-error",
            )
        self.proc.stdin.write(rgb.tobytes())
        self.count += 1

    def close(self) -> Path:
        if self._closed:
            return self.dest_path
        self._closed = True
        if self.proc.stdin:
            self.proc.stdin.close()
        stderr = self.proc.stderr.read() if self.proc.stderr else b""
        code = self.proc.wait()
        if code != 0 or self.count == 0:
            raise PrevisError(
                "ffmpeg encode failed",
                stderr.decode("utf-8", errors="replace")[-2000:] or "no frames encoded",
                status=500,
                type_slug="encode-error",
                extra={"frames": self.count},
            )
        return self.dest_path

    def abort(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        self.proc.kill()
        self.proc.wait()

    def __enter__(self) -> "RgbStreamEncoder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self.abort()
        else:
            self.close()


def encode_rgb_frames(
    frames: Iterable[np.ndarray],
    dest: str | Path,
    *,
    width: int,
    height: int,
    fps: float,
) -> Path:
    encoder = RgbStreamEncoder(dest, width=width, height=height, fps=fps)
    try:
        for frame in frames:
            encoder.write(frame)
        return encoder.close()
    except Exception:
        encoder.abort()
        raise


def probe_video(path: str | Path) -> dict:
    require_ffprobe()
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,nb_frames,codec_name,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise PrevisError(
            "ffprobe failed",
            result.stderr[-2000:],
            status=500,
            type_slug="probe-error",
            instance=str(path),
        )
    payload = json.loads(result.stdout or "{}")
    stream = (payload.get("streams") or [{}])[0]
    duration = stream.get("duration") or (payload.get("format") or {}).get("duration")
    return {
        "path": str(path),
        "codec": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "nb_frames": stream.get("nb_frames"),
        "duration": float(duration) if duration not in (None, "N/A") else None,
        "r_frame_rate": stream.get("r_frame_rate"),
    }
