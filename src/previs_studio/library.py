"""Local library: stable film directories, transient jobs and per-film editor mounts."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from fractions import Fraction
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
from .production import routes, take_path
import time
import uuid

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
import yaml

from .errors import PrevisError
from .ffmpeg_util import probe_video
from .paths import contained_path
from .previs import render_frame, render_previs, project_render_fingerprint
from .project import init_project, load_project
from .schema import validate_document
from .serve import WEB_DIR, create_app
from .story import plan
from .story_media import compose, cue, decode, import_photo, narrate, RATE


def atomic(path, text):
    tmp = path.with_name("." + uuid.uuid4().hex)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def publish(folder, project, meta, render, update):
    validate_document(project)
    path = folder / "project.yaml"
    if path.exists():
        history = folder / ".previs-studio" / "project.yaml" / "history"
        history.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, history / f"{time.time_ns()}.yaml")
    atomic(
        path,
        yaml.dump(
            project,
            Dumper=getattr(yaml, "CSafeDumper", yaml.SafeDumper),
            allow_unicode=True,
            sort_keys=False,
        ),
    )
    if meta["kind"] != "video":
        for shot in project["shots"]:
            image = render_frame(
                project, shot, shot["duration"] * 0.72, global_time=0, hud=False
            )
            image.thumbnail((640, 360))
            image.save(folder / (shot["id"] + ".jpg"), quality=89)
    atomic(folder / "film.json", json.dumps(meta, ensure_ascii=False))
    if render:
        update(67, "正在繪製動畫、混音與編碼…")
        render_previs(path)


def arrange(folder, project, voice, subtitles, update):
    music = folder / "music"
    length = sum(s["duration"] for s in project["shots"])
    raw = decode(music, length) if music.is_file() else b""
    offset = 0
    for i, s in enumerate(project["shots"]):
        update(
            35 + int(28 * i / len(project["shots"])), f"正在製作第 {i + 1} 鏡的聲畫…"
        )
        s["story"]["subtitles"] = subtitles
        tracks = [a for a in s.get("audio", []) if a["label"] not in ("旁白", "原聲帶")]
        end = offset + round(RATE * s["duration"]) * 2
        if raw[offset:end]:
            tracks.append(cue("原聲帶", raw[offset:end], 0.24 if voice else 0.65))
        offset = end
        if voice:
            speech = narrate(s)
            if speech:
                tracks.append(speech)
        s["audio"] = tracks


def footage(folder):
    source = folder / "source.mp4"
    probe = probe_video(source)
    length = probe["duration"]
    if not probe["width"] or not length or not 0 < length <= 120:
        raise ValueError("請選擇 120 秒以內的影片。")
    cap = cv2.VideoCapture(str(source))
    try:
        ok, image = cap.read()
        if not ok:
            raise ValueError("影片無法解碼。")
        cv2.imwrite(str(folder / "S01.jpg"), image)
    finally:
        cap.release()
    width, height = probe["width"], probe["height"]
    return dict(
        schema_version="1.0",
        project=dict(id="take", title="影片修補"),
        output=dict(
            width=width,
            height=height,
            fps=float(Fraction(probe["r_frame_rate"])),
            director_hud=False,
        ),
        shots=[dict(id="S01", title="原始片段", duration=length)],
        post=dict(source=source.name, ops=[]),
    )


def describe(folder, detail=True):
    meta = read(folder / "film.json")
    project = load_project(folder / "project.yaml")
    key = folder.name
    base = f"/studio/{key}/"
    updated = (folder / "project.yaml").stat().st_mtime_ns
    url = f"/?film={key}"
    out = folder / "output"
    report = read(out / "previs_report.json")
    ready = (out / "previs.mp4").is_file() and report.get(
        "fingerprint"
    ) == project_render_fingerprint(project)
    movie = base + "media/previs.mp4"
    if meta["kind"] == "video":
        ready = (out / "post.mp4").is_file() and (
            out / "post.mp4"
        ).stat().st_mtime_ns >= updated
        movie = base + "media/post.mp4"

    def cover(s):
        return (
            f"/covers/{key}/{s['id']}.jpg?v={updated}"
            if (folder / (s["id"] + ".jpg")).exists()
            else ""
        )

    shots = project["shots"]
    data = dict(
        **meta,
        id=key,
        title=project["project"]["title"],
        ready=ready,
        updated=updated,
        movie=movie + f"?v={updated}" if ready else "",
        editor=base,
        url=url,
        cover=cover(shots[len(shots) // 2]),
        duration=sum(s["duration"] for s in shots),
    )
    if detail:
        take = take_path(folder, project)
        post_path = out / "post.mp4"
        current_post = post_path.is_file() and post_path.stat().st_mtime_ns >= updated
        fps = project["output"]["fps"]
        data.update(
            fps=fps,
            previs=data["movie"] if meta["kind"] != "video" and ready else None,
            take=f"/api/films/{key}/take?v={updated}" if take else None,
            post=base + f"media/post.mp4?v={post_path.stat().st_mtime_ns}"
            if current_post
            else None,
        )
        if (
            meta.get("aligned_to")
            and take
            and meta["aligned_to"] != project_render_fingerprint(project)
        ):
            data["warning"] = "預演已變更，請重新核對製作版本與時間點。"
        lengths = (
            {
                s["id"]: s["frames"] / fps
                for s in read(out / "post_report.json").get("shots", [])
            }
            if current_post
            else {}
        )
        data["prompt"] = project["project"].get("description", "")
        data["shots"] = [
            dict(
                id=s["id"],
                title=s.get("title", s["id"]),
                duration=s["duration"],
                postDuration=lengths.get(s["id"], s["duration"]),
                cover=cover(s),
                **{
                    k: s.get("story", {}).get(k)
                    for k in ("caption", "mood", "zoom", "action", "camera")
                },
            )
            for s in shots
        ]
    return data


def create_library(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Previs Studio")
    pool = ThreadPoolExecutor(max_workers=1)
    jobs = {}
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    def folder(key):
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise HTTPException(404, "找不到作品。")
        path = contained_path(root, key)
        if not path.is_dir():
            raise HTTPException(404, "找不到作品。")
        return path

    @lru_cache(64)
    def editor(key):
        return create_app(folder(key) / "project.yaml")

    async def nested(scope, receive, send):
        applet = editor(scope["path_params"]["film"])
        await applet(scope, receive, send)

    app.mount("/studio/{film}", nested)

    def enqueue(work):
        token = uuid.uuid4().hex
        info = jobs[token] = dict(state="running", progress=1, message="等待工作室…")

        def update(progress, message):
            info.update(progress=progress, message=message)

        def task():
            try:
                key = work(update)
                info.update(id=key, state="done", progress=100, message="完成")
            except Exception as exc:
                logging.exception("film job failed")
                message = "無法製作，請確認檔案格式、片長與輸入內容，然後再試。"
                if isinstance(exc, ValueError) and any(
                    "\u3400" <= c <= "\u9fff" for c in str(exc)
                ):
                    message = str(exc)[:200]
                if isinstance(exc, PrevisError):
                    message = exc.detail
                info.update(state="error", message=message)

        pool.submit(task)
        return {"job": token}

    @app.get("/")
    def home():
        return FileResponse(WEB_DIR / "home.html")

    @app.get("/api/library")
    def projects():
        rows = []
        for p in root.glob("*/film.json"):
            try:
                rows.append(describe(folder(p.parent.name), False))
            except Exception:
                logging.warning("Unreadable film %s", p.parent.name)
        return dict(
            ai=bool(
                os.environ.get("PREVIS_LOCAL_CLI")
                or os.environ.get("PREVIS_LOCAL_PORT")
            ),
            voice=bool(shutil.which("say")),
            projects=sorted(rows, key=lambda r: r["updated"], reverse=True),
        )

    @app.get("/api/draft")
    def get_draft(film: str = ""):
        return read((folder(film) if film else root) / ".draft.json") or {"data": {}}

    @app.put("/api/draft")
    def draft(body: dict, film: str = ""):
        text = json.dumps(body, ensure_ascii=False)
        if len(text) > 65536:
            raise HTTPException(413, "草稿太長。")
        atomic((folder(film) if film else root) / ".draft.json", text)
        return {"ok": True}

    @app.post("/api/array")
    def array_demo():
        def work(update):
            key = uuid.uuid4().hex
            dest = root / key
            dest.mkdir()
            project = load_project(WEB_DIR.parent / "templates" / "array.yaml")
            publish(
                dest,
                project,
                dict(
                    kind="demo",
                    engine="stage",
                    voice=False,
                    subtitles=False,
                    warning="",
                ),
                True,
                update,
            )
            return key

        return enqueue(work)

    @app.get("/demo")
    def demo():
        key = uuid.uuid4().hex
        dest = root / key
        init_project(dest, relay=True)
        project = load_project(dest / "project.yaml")
        publish(
            dest,
            project,
            dict(kind="demo", engine="rules", voice=False, subtitles=False, warning=""),
            False,
            None,
        )
        return RedirectResponse(f"/studio/{key}/")

    @app.get("/api/jobs/{job}")
    def status(job: str):
        if job not in jobs:
            raise HTTPException(404, "製作紀錄已過期，請到我的作品確認。")
        return jobs[job]

    @app.get("/api/films/{key}")
    def film(key: str):
        return describe(folder(key))

    @app.get("/covers/{key}/{shot}.jpg")
    def cover(key: str, shot: str):
        path = contained_path(folder(key), shot + ".jpg")
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    @app.get("/gallery/{name}.jpg")
    @lru_cache(3)
    def gallery(name: str):
        prompts = {"fox": "月球狐狸地球", "whale": "鯨魚海星星", "cat": "城市小貓燈籠"}
        if name not in prompts:
            raise HTTPException(404)
        project = plan(prompts[name], 20, "rules")[0]
        shot = project["shots"][2]
        shot["story"].update(
            subtitles=False, mood="lonely" if name != "cat" else "warm"
        )
        buf = io.BytesIO()
        compose(project, shot, 3).save(buf, "JPEG", quality=94)
        return Response(buf.getvalue(), media_type="image/jpeg")

    @app.post("/api/create")
    def create(
        prompt: str = Form("", max_length=2000),
        kind: str = Form("story"),
        engine: str = Form("auto"),
        mode: str = Form("quick"),
        duration: int = Form(0),
        voice: bool = Form(False),
        subtitles: bool = Form(True),
        file: UploadFile | None = File(None),
        music: UploadFile | None = File(None),
    ):
        if (
            kind not in ("image", "video", "story")
            or engine not in ("rules", "local", "auto")
            or mode not in ("quick", "direct")
        ):
            raise HTTPException(422, "請重新選擇製作方式。")
        if (kind == "story" and not prompt.strip()) or (kind != "story" and not file):
            raise HTTPException(422, "請輸入故事或選取素材。")
        key = uuid.uuid4().hex
        dest = root / key
        dest.mkdir()
        for upload, name, limit in [
            (
                file,
                "source.mp4" if kind == "video" else "photo",
                200 if kind == "video" else 30,
            ),
            (music, "music", 30),
        ]:
            if upload:
                if (upload.size or 0) > limit * 1000000:
                    raise HTTPException(413, "檔案太大。")
                with (dest / name).open("xb") as stream:
                    shutil.copyfileobj(upload.file, stream)

        def work(update):
            update(
                8, "正在檢查影片…" if kind == "video" else "正在設計角色、場景與分鏡…"
            )
            if kind == "video":
                project = footage(dest)
                project["project"]["title"] = (
                    Path(file.filename or "匯入影片").stem[:60] or "影片修補"
                )
                used, warning = "source", ""
            else:
                image = import_photo(dest / "photo") if kind == "image" else None
                project, used, warning = plan(
                    prompt or "一幅照片的回憶", duration, engine
                )
                if image:
                    for shot in project["shots"]:
                        shot["story"]["image"] = image
                arrange(dest, project, voice, subtitles, update)
            meta = dict(
                kind=kind,
                engine=used,
                warning=warning,
                voice=voice,
                subtitles=subtitles,
            )
            publish(dest, project, meta, kind != "video" and mode == "quick", update)
            return key

        return enqueue(work)

    @app.post("/api/films/{key}")
    def edit(key: str, body: dict):
        dest = folder(key)
        stamp = (dest / "project.yaml").stat().st_mtime_ns

        def work(update):
            with editor(key).state.write_lock:
                if (dest / "project.yaml").stat().st_mtime_ns != stamp:
                    raise ValueError("作品已變更，請重新載入。")
                project = load_project(dest / "project.yaml")
                meta = read(dest / "film.json")
                if meta["kind"] not in ("story", "image"):
                    raise ValueError("請從專業工作室編輯此作品。")
                for shot, new in zip(project["shots"], body["shots"], strict=True):
                    if shot["id"] != new["id"] or "story" not in shot:
                        raise ValueError("分鏡已變更，請重新載入。")
                    if "duration" in new:
                        shot["duration"] = new["duration"]
                    if new.get("camera"):
                        shot["story"]["camera"] = new["camera"]
                    shot["title"] = new["title"]
                    for k in ("caption", "action", "mood", "zoom"):
                        shot["story"][k] = new[k]
                meta.update(
                    voice=bool(body["voice"]), subtitles=bool(body["subtitles"])
                )
                validate_document(project)
                arrange(dest, project, meta["voice"], meta["subtitles"], update)
                publish(dest, project, meta, body.get("render"), update)
            return key

        return enqueue(work)

    routes(app, folder, editor, publish, read)
    return app
