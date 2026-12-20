"""Project initialization and loading helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from previs_studio.errors import PrevisError
from previs_studio.schema import load_yaml_file, validate_document

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "starter.project.yaml"

STARTER_YAML = """schema_version: "1.0"
project:
  id: untitled-previs
  title: Untitled Previs
  description: A starter previs project. Edit shots, then run previs-studio previs.
  created: "2026-01-01"
output:
  width: 960
  height: 540
  fps: 24
  director_hud: true
scene:
  lighting: dusk
  palette:
    sky: "#1B2744"
    horizon: "#E08A3C"
    ground: "#2A2218"
    accent: "#00E5FF"
    fill: "#C45C26"
    ink: "#F4EFE6"
shots:
  - id: S01
    title: Establishing
    duration: 3.0
    prompt: Wide dusk establishing shot of the scene.
    camera:
      move: pan
      from: {x: -20, y: 0, zoom: 1.0}
      to: {x: 24, y: 0, zoom: 1.05}
    beats:
      - {t: 0.0, label: Open}
      - {t: 1.6, label: Reveal}
    actors:
      - id: hero
        kind: robot
        label: Hero
        color: "#7EC8E3"
        accent: "#00E5FF"
        space: "2.5d"
        keyframes:
          - {t: 0.0, x: 0.22, y: 0.72, scale: 1.0}
          - {t: 3.0, x: 0.40, y: 0.70, scale: 1.05}
    props:
      - id: marker
        kind: crate
        label: Marker
        color: "#C0C8D4"
        keyframes:
          - {t: 0.0, x: 0.70, y: 0.74, scale: 1.0}
production_pack:
  takes_per_shot: 2
  default_provider: generic-mid
  providers:
    - {id: generic-low, name: Generic low, usd_per_second: 0.02}
    - {id: generic-mid, name: Generic mid, usd_per_second: 0.05}
    - {id: generic-high, name: Generic high, usd_per_second: 0.12}
post:
  source: previs
  ops: []
"""


def starter_yaml() -> str:
    if TEMPLATE_PATH.is_file():
        return TEMPLATE_PATH.read_text(encoding="utf-8")
    return STARTER_YAML


def init_project(directory: str | Path, *, force: bool = False, relay: bool = False, story: str = "", engine: str = "auto") -> dict[str, Any]:
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    project_path = root / "project.yaml"
    if project_path.exists() and not force:
        raise PrevisError(
            "Project already exists",
            f"{project_path} already exists. Pass force=true to overwrite.",
            status=409,
            type_slug="already-exists",
            instance=str(project_path),
        )
    text = TEMPLATE_PATH.with_name("relay.yaml").read_text() if relay else starter_yaml()
    details = {}
    if story:
        import yaml
        from .story import plan
        if relay or engine not in {"auto","local","rules"}:
            raise PrevisError("Invalid story options", "Choose a story engine without relay", status=422)
        project,used,note=plan(story,engine=engine)
        text=yaml.safe_dump(project,sort_keys=False,allow_unicode=True)
        details.update(engine=used,warning=note)
    project_path.write_text(text, encoding="utf-8")
    (root / "output").mkdir(exist_ok=True)
    return {
        "ok": True,
        **details,
        "directory": str(root),
        "project": str(project_path),
        "schema_version": "1.0",
    }


def load_project(path: str | Path) -> dict[str, Any]:
    data = load_yaml_file(path)
    validate_document(data, instance=str(path))
    return data


def project_root_for(path: str | Path) -> Path:
    return Path(path).resolve().parent


def default_output_dir(project_path: str | Path) -> Path:
    return project_root_for(project_path) / "output"
