"""Local production gate. Media comes back as a take, never overwrites the draft."""

from pathlib import Path
from copy import deepcopy
import io
import math
import shutil
import time
import uuid

import cv2
from fastapi import HTTPException, UploadFile
from fastapi.responses import Response, FileResponse
from .errors import PrevisError
from .ffmpeg_util import probe_video
from .pack import build_production_pack
from .paths import contained_path
from .previs import render_frame, project_render_fingerprint
from .project import load_project


def span(project):
    fps = project["output"]["fps"]
    return sum(max(1, round(s["duration"] * fps)) for s in project["shots"]) / fps


def clean_frame(project, number):
    fps = project["output"]["fps"]
    index = number
    for shot in project["shots"]:
        count = max(1, round(shot["duration"] * fps))
        if 0 <= index < count:
            shot = deepcopy(shot)
            if "story" in shot:
                shot["story"]["subtitles"] = False
            return render_frame(
                project, shot, index / fps, global_time=number / fps, hud=False
            )
        index -= count
    raise HTTPException(422, "時間超出影片。")


def take_path(dest, project):
    path = project.get("post", {}).get("source", "previs")
    if path == "source.mp4" or (
        path.startswith("imports/") and Path(path).suffix == ".mp4"
    ):
        candidate = contained_path(dest, path)
        if candidate.is_file():
            return candidate


def routes(app, folder, editor, publish, read):
    @app.get("/api/films/{key}/still")
    def still(key: str, frame: int):
        project = load_project(folder(key) / "project.yaml")
        buf = io.BytesIO()
        clean_frame(project, frame).save(buf, "PNG")
        return Response(
            buf.getvalue(),
            media_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="frame-{frame:06}.png"'
            },
        )

    @app.get("/api/films/{key}/take")
    def source(key: str):
        dest = folder(key)
        candidate = take_path(dest, load_project(dest / "project.yaml"))
        if not candidate:
            raise HTTPException(404, "找不到製作版本。")
        return FileResponse(candidate)

    @app.post("/api/films/{key}/pack")
    def package(key: str):
        with editor(key).state.write_lock:
            build_production_pack(folder(key) / "project.yaml")
        return {"url": f"/studio/{key}/api/download"}

    @app.post("/api/films/{key}/take")
    def ingest(key: str, file: UploadFile):
        dest = folder(key)
        if (file.size or 0) > 200000000:
            raise HTTPException(413, "影片上限 200 MB。")
        imports = contained_path(dest, "imports")
        imports.mkdir(exist_ok=True)
        target = imports / (uuid.uuid4().hex + ".mp4")
        with target.open("xb") as stream:
            shutil.copyfileobj(file.file, stream)
        try:
            with editor(key).state.write_lock:
                project = load_project(dest / "project.yaml")
                info = probe_video(target)
                width, height, duration = (
                    info["width"],
                    info["height"],
                    info["duration"],
                )
                output = project["output"]
                if (
                    not width
                    or not height
                    or not duration
                    or not math.isfinite(duration)
                ):
                    raise HTTPException(422, "需要可播放的影片。")
                if abs(duration - span(project)) > 1 / output["fps"] + 0.001:
                    raise HTTPException(
                        422,
                        f"這版是 {duration:.2f} 秒。請提供與預演相同的 {span(project):.2f} 秒影片，容許一格誤差。",
                    )
                if (
                    abs((width / height) / (output["width"] / output["height"]) - 1)
                    > 0.01
                ):
                    raise HTTPException(422, "長寬比與預演不符，請先調整構圖。")
                cap = cv2.VideoCapture(str(target))
                try:
                    if not cap.read()[0]:
                        raise HTTPException(422, "影片開頭無法解碼。")
                finally:
                    cap.release()
                meta = read(dest / "film.json")
                meta["aligned_to"] = project_render_fingerprint(project)
                project.setdefault("post", {"ops": []})["source"] = (
                    "imports/" + target.name
                )
                publish(dest, project, meta, False, None)
        except PrevisError as error:
            target.unlink(missing_ok=True)
            raise HTTPException(422, "影片無法讀取，請確認檔案格式。") from error
        except HTTPException:
            target.unlink(missing_ok=True)
            raise
        return {"ok": True}
