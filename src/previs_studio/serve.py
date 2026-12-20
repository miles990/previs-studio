"""Local visual Web UI and JSON API."""

from __future__ import annotations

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


class YamlBody(BaseModel):
    yaml: str | None = None


def _problem_response(exc: PrevisError) -> JSONResponse:
    return JSONResponse(exc.to_problem(), status_code=exc.status, media_type="application/problem+json")


def create_app(project: str | Path = "project.yaml") -> FastAPI:
    project_path = Path(project).resolve()
    app = FastAPI(title="previs-studio", version="0.1.0")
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
        current_project().write_text(body.yaml, encoding="utf-8")
        return {"ok": True, "saved": str(current_project()), "validation": report}

    @app.post("/api/validate")
    def api_validate(body: YamlBody | None = None) -> dict[str, Any]:
        if body and body.yaml is not None:
            return validate_yaml_text(body.yaml, instance=str(current_project()))
        return validate_project(current_project())

    @app.post("/api/previs")
    def api_previs() -> dict[str, Any]:
        return render_previs(current_project(), output_dir())

    @app.post("/api/pack")
    def api_pack() -> dict[str, Any]:
        return build_production_pack(current_project(), output_dir())

    @app.post("/api/post")
    def api_post() -> dict[str, Any]:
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
