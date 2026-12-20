"""Local visual Web UI and JSON API."""

from __future__ import annotations

import io
import cv2
import time
import threading
from PIL import Image
import shutil
import uuid
import yaml
from fastapi import UploadFile
from .continuity import notes
from .direct import direct
from .ffmpeg_util import probe_video
from .paths import contained_path
from .previs import render_frame
from .schema import validate_document, parse_yaml
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from previs_studio.errors import PrevisError
from previs_studio.manifest import get_manifest
from previs_studio.pack import build_production_pack, estimate_costs
from previs_studio.post import apply_post_ops
from previs_studio.previs import render_previs
from previs_studio.project import default_output_dir, load_project
from previs_studio.schema import load_yaml_file, validate_project, validate_yaml_text

WEB_DIR = Path(__file__).resolve().parent / "web"


class Draft(BaseModel):
    project: dict
    index: int = 0
    t: float = 0
    text: str = ""
    repair: bool = False

    def selected(self):
        validate_document(self.project)
        if not 0 <= self.index < len(self.project["shots"]):
            raise HTTPException(422, detail="Choose a valid shot")
        return self.project["shots"][self.index]


class YamlBody(BaseModel):
    yaml: str | None = None


def _problem_response(exc: PrevisError) -> JSONResponse:
    return JSONResponse(exc.to_problem(), status_code=exc.status, media_type="application/problem+json")


def create_app(project: str | Path = "project.yaml") -> FastAPI:
    project_path = Path(project).resolve()
    write_lock = threading.RLock()
    history = contained_path(project_path.parent, ".previs-studio", project_path.name, "history")
    app = FastAPI(title="previs-studio", version="0.2.0")
    app.state.write_lock = write_lock
    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    def current_project() -> Path:
        return project_path

    def output_dir() -> Path:
        return default_output_dir(current_project())

    @app.exception_handler(PrevisError)
    async def previs_error_handler(_request: Request, exc: PrevisError) -> JSONResponse:
        return _problem_response(exc)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        index_path = WEB_DIR / "index.html"
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    @app.get("/api/history")
    def versions():
        files = sorted(history.glob("*.yaml"), reverse=True)[:20]
        return {"versions": [{"id": p.stem, "yaml": p.read_text()} for p in files if not p.is_symlink()]}

    @app.get("/api/relay")
    def relay():
        return load_project(WEB_DIR.parent / "templates" / "relay.yaml")

    @app.post("/api/parse")
    def parse(body: YamlBody):
        data = parse_yaml(body.yaml or "")
        validate_document(data)
        return {"project": data, "continuity": list(notes(data))}

    @app.post("/api/dump")
    def dump(body: Draft):
        return {"yaml": yaml.safe_dump(body.project, sort_keys=False, allow_unicode=True)}

    @app.post("/api/frame")
    def frame(body: Draft):
        shot = body.selected()
        t = min(max(body.t, 0), shot["duration"])
        source = body.project.get("post", {}).get("source", "previs")
        if body.repair and source not in ("previs", "output/previs.mp4"):
            path = contained_path(project_path.parent, source)
            capture = cv2.VideoCapture(str(path))
            try:
                offset = sum(s["duration"] for s in body.project["shots"][:body.index])
                capture.set(cv2.CAP_PROP_POS_MSEC, 1000*(offset+t))
                ok, pixels = capture.read()
                if not ok:
                    raise HTTPException(422, detail="No source frame at this time")
                output = body.project["output"]
                image = Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB)).resize(
                    (output["width"], output["height"]))
            finally:
                capture.release()
        else:
            image = render_frame(body.project, shot, t, global_time=t, hud=False)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=92)
        return Response(buffer.getvalue(), media_type="image/jpeg")

    @app.post("/api/direct")
    def propose(body: Draft):
        body.selected()
        return direct(body.project, body.index, body.text)

    @app.post("/api/import")
    def upload(file: UploadFile):
        folder = contained_path(project_path.parent, "imports")
        folder.mkdir(exist_ok=True)
        target = folder / f"{uuid.uuid4().hex}.mp4"
        try:
            with target.open("xb") as dest:
                shutil.copyfileobj(file.file, dest)
            if not probe_video(target).get("width"):
                raise ValueError("Missing video")
        except Exception:
            target.unlink(missing_ok=True)
            raise HTTPException(422, detail="Cannot decode video")
        return {"source": f"imports/{target.name}"}

    @app.get("/api/download")
    def download():
        path = contained_path(output_dir(), "production.zip")
        if not path.is_file():
            raise HTTPException(404, detail="Build a pack first")
        return FileResponse(path, filename="production.zip")

    @app.get("/api/manifest")
    def api_manifest() -> dict[str, Any]:
        return get_manifest()

    @app.get("/api/project")
    def api_get_project() -> dict[str, Any]:
        path = current_project()
        if not path.is_file():
            raise PrevisError(
                "Project file not found",
                f"No file at {path}",
                status=404,
                type_slug="not-found",
                instance=str(path),
            )
        text = path.read_text(encoding="utf-8")
        data = load_yaml_file(path)
        validation = None
        error = None
        try:
            validation = validate_project(path)
        except PrevisError as exc:
            error = exc.to_problem()
        costs = None
        try:
            costs = estimate_costs(data)
        except Exception:
            costs = None
        return {
            "path": str(path),
            "yaml": text,
            "validation": validation,
            "error": error,
            "costs": costs,
            "output_dir": str(output_dir()),
        }

    @app.put("/api/project")
    def api_put_project(body: YamlBody) -> dict[str, Any]:
        if body.yaml is None:
            raise PrevisError("Missing YAML", "Request body must include yaml.", status=400, type_slug="invalid-yaml")
        report = validate_yaml_text(body.yaml, instance=str(current_project()))
        with write_lock:
            if project_path.exists() and project_path.read_text() != body.yaml:
                history.mkdir(parents=True, exist_ok=True)
                shutil.copy2(project_path, history / f"{time.time_ns()}.yaml")
            temp = project_path.with_name(f".{uuid.uuid4().hex}.yaml")
            try:
                temp.write_text(body.yaml, encoding="utf-8")
                if project_path.exists():
                    shutil.copymode(project_path, temp)
                temp.replace(project_path)
            finally:
                temp.unlink(missing_ok=True)
        return {"ok": True, "saved": str(current_project()), "validation": report}

    @app.post("/api/validate")
    def api_validate(body: YamlBody | None = None) -> dict[str, Any]:
        if body and body.yaml is not None:
            return validate_yaml_text(body.yaml, instance=str(current_project()))
        return validate_project(current_project())

    @app.post("/api/previs")
    def api_previs() -> dict[str, Any]:
        with write_lock:
            return render_previs(current_project(), output_dir())

    @app.post("/api/pack")
    def api_pack() -> dict[str, Any]:
        with write_lock:
            return build_production_pack(current_project(), output_dir())

    @app.post("/api/post")
    def api_post() -> dict[str, Any]:
        with write_lock:
            return apply_post_ops(current_project(), output_dir())

    @app.get("/api/status")
    def api_status() -> dict[str, Any]:
        out = output_dir()
        post_report = out / "post_report.json"
        pack_json = out / "pack" / "production_pack.json"
        previs_report = out / "previs_report.json"
        payload: dict[str, Any] = {
            "project": str(current_project()),
            "output_dir": str(out),
            "previs_mp4": (out / "previs.mp4").is_file(),
            "post_mp4": (out / "post.mp4").is_file(),
            "pack": pack_json.is_file(),
        }
        if previs_report.is_file():
            import json

            payload["previs"] = json.loads(previs_report.read_text(encoding="utf-8"))
        if post_report.is_file():
            import json

            payload["post"] = json.loads(post_report.read_text(encoding="utf-8"))
        if pack_json.is_file():
            import json

            payload["production_pack"] = json.loads(pack_json.read_text(encoding="utf-8"))
        try:
            payload["costs"] = estimate_costs(load_project(current_project()))
        except PrevisError:
            payload["costs"] = None
        return payload

    @app.get("/media/{resource_path:path}")
    def media(resource_path: str) -> Response:
        root = output_dir().resolve()
        target = (root / resource_path).resolve()
        if root not in target.parents and target != root:
            raise HTTPException(status_code=403, detail="Forbidden")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(target)

    return app


def run_server(*, project: str = "project.yaml", host: str = "127.0.0.1", port: int = 8765) -> None:
    import uvicorn

    app = create_app(project)
    uvicorn.run(app, host=host, port=port, log_level="info")
