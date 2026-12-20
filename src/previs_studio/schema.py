"""Load and validate project.yaml against the shipped JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from previs_studio.errors import PrevisError

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "project.schema.json"
SCHEMA_VERSION = "1.0"


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def parse_yaml(text: str, *, instance: str | None = None) -> dict[str, Any]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PrevisError(
            "Invalid YAML",
            str(exc),
            status=400,
            type_slug="invalid-yaml",
            instance=instance,
        ) from exc
    if not isinstance(data, dict):
        raise PrevisError(
            "Invalid project document",
            "project.yaml must contain a mapping at the top level.",
            status=400,
            type_slug="invalid-yaml",
            instance=instance,
        )
    return data


def load_yaml_file(path: str | Path) -> dict[str, Any]:
    project_path = Path(path)
    if not project_path.is_file():
        raise PrevisError(
            "Project file not found",
            f"No file at {project_path}",
            status=404,
            type_slug="not-found",
            instance=str(project_path),
        )
    return parse_yaml(project_path.read_text(encoding="utf-8"), instance=str(project_path))


def _semantic_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    shots = data.get("shots") or []
    shot_ids: list[str] = []
    for shot in shots:
        shot_id = shot.get("id")
        if shot_id in shot_ids:
            errors.append(f"Duplicate shot id: {shot_id}")
        shot_ids.append(shot_id)
        duration = float(shot.get("duration") or 0)
        for beat in shot.get("beats") or []:
            if float(beat.get("t", 0)) > duration + 1e-6:
                errors.append(f"Shot {shot_id}: beat t={beat.get('t')} exceeds duration {duration}")
        for group in ("actors", "props"):
            for entity in shot.get(group) or []:
                for kf in entity.get("keyframes") or []:
                    if float(kf.get("t", 0)) > duration + 1e-6:
                        errors.append(
                            f"Shot {shot_id}: {group} {entity.get('id')} keyframe t={kf.get('t')} exceeds duration"
                        )
    known = set(shot_ids)
    for op in (data.get("post") or {}).get("ops") or []:
        shot_ref = op.get("shot")
        if shot_ref and shot_ref not in known:
            errors.append(f"Post op {op.get('id')} references unknown shot {shot_ref}")
    pack = data.get("production_pack") or {}
    providers = pack.get("providers") or []
    provider_ids = {p.get("id") for p in providers}
    default_provider = pack.get("default_provider")
    if default_provider and provider_ids and default_provider not in provider_ids:
        errors.append(f"production_pack.default_provider '{default_provider}' is not in providers")
    return errors


def validate_document(data: dict[str, Any], *, instance: str | None = None) -> dict[str, Any]:
    validator = Draft202012Validator(load_schema())
    schema_errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    formatted = []
    for err in schema_errors:
        path = ".".join(str(p) for p in err.path) or "$"
        formatted.append({"path": path, "message": err.message})
    for message in _semantic_errors(data):
        formatted.append({"path": "$", "message": message})
    if formatted:
        raise PrevisError(
            "Project validation failed",
            f"{len(formatted)} schema or semantic error(s) in project.yaml",
            status=422,
            type_slug="validation-error",
            instance=instance,
            extra={"errors": formatted},
        )
    shots = data["shots"]
    duration = sum(float(s["duration"]) for s in shots)
    return {
        "ok": True,
        "schema_version": data["schema_version"],
        "project_id": data["project"]["id"],
        "shot_count": len(shots),
        "duration_seconds": round(duration, 3),
        "post_ops": len((data.get("post") or {}).get("ops") or []),
    }


def validate_project(path: str | Path) -> dict[str, Any]:
    data = load_yaml_file(path)
    report = validate_document(data, instance=str(path))
    report["path"] = str(Path(path))
    return report


def validate_yaml_text(text: str, *, instance: str | None = "project.yaml") -> dict[str, Any]:
    data = parse_yaml(text, instance=instance)
    return validate_document(data, instance=instance)
