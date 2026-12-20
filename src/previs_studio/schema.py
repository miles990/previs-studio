"""Load and validate project.yaml against the shipped JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from previs_studio.errors import PrevisError
from previs_studio.paths import SAFE_SHOT_ID

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "project.schema.json"
SCHEMA_VERSION = "1.0"


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def parse_yaml(text: str, *, instance: str | None = None) -> dict[str, Any]:
    try:
        data = yaml.load(text,Loader=getattr(yaml,"CSafeLoader",yaml.SafeLoader))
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


def _as_mapping(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _semantic_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    shots = _as_list(data.get("shots"))
    shot_ids: list[str] = []
    for shot in shots:
        mapping = _as_mapping(shot)
        if mapping is None:
            errors.append("Each shot must be a mapping")
            continue
        shot_id = mapping.get("id")
        if not isinstance(shot_id, str) or ".." in shot_id or not SAFE_SHOT_ID.fullmatch(shot_id):
            errors.append(f"Unsafe shot id: {shot_id!r}")
        if shot_id in shot_ids:
            errors.append(f"Duplicate shot id: {shot_id}")
        if isinstance(shot_id, str):
            shot_ids.append(shot_id)
        try:
            duration = float(mapping.get("duration") or 0)
        except (TypeError, ValueError):
            errors.append(f"Shot {shot_id}: duration must be a number")
            continue
        for beat in _as_list(mapping.get("beats")):
            beat_map = _as_mapping(beat)
            if beat_map is None:
                errors.append(f"Shot {shot_id}: beat must be a mapping")
                continue
            try:
                beat_t = float(beat_map.get("t", 0))
            except (TypeError, ValueError):
                errors.append(f"Shot {shot_id}: beat t must be a number")
                continue
            if beat_t > duration + 1e-6:
                errors.append(f"Shot {shot_id}: beat t={beat_map.get('t')} exceeds duration {duration}")
        for group in ("actors", "props"):
            for entity in _as_list(mapping.get(group)):
                entity_map = _as_mapping(entity)
                if entity_map is None:
                    errors.append(f"Shot {shot_id}: {group} entry must be a mapping")
                    continue
                for kf in _as_list(entity_map.get("keyframes")):
                    kf_map = _as_mapping(kf)
                    if kf_map is None:
                        errors.append(f"Shot {shot_id}: keyframe must be a mapping")
                        continue
                    try:
                        kf_t = float(kf_map.get("t", 0))
                    except (TypeError, ValueError):
                        errors.append(f"Shot {shot_id}: keyframe t must be a number")
                        continue
                    if kf_t > duration + 1e-6:
                        errors.append(
                            f"Shot {shot_id}: {group} {entity_map.get('id')} keyframe t={kf_map.get('t')} exceeds duration"
                        )
    known = set(shot_ids)
    post = _as_mapping(data.get("post")) or {}
    for op in _as_list(post.get("ops")):
        op_map = _as_mapping(op)
        if op_map is None:
            errors.append("Each post op must be a mapping")
            continue
        if "roi_end" in op_map:
            if op_map.get("track") or not op_map.get("roi") or op_map["type"] not in ("patch_text","recolor_mask"):
                errors.append("roi_end requires a manual text or recolor region without tracking")
            x, y, w, h = op_map["roi_end"]
            if w <= 0 or h <= 0 or x+w > 1.000001 or y+h > 1.000001:
                errors.append("End region must fit inside the image")
        roi = op_map.get("roi")
        if isinstance(roi, list) and len(roi) == 4 and all(isinstance(x, (int, float)) for x in roi):
            x, y, w, h = roi
            if w <= 0 or h <= 0 or x+w > 1.000001 or y+h > 1.000001:
                errors.append(f"Post op {op_map.get('id')} region must fit inside the image")
        shot_ref = op_map.get("shot")
        if shot_ref and shot_ref not in known:
            errors.append(f"Post op {op_map.get('id')} references unknown shot {shot_ref}")
    pack = _as_mapping(data.get("production_pack")) or {}
    providers = _as_list(pack.get("providers"))
    provider_ids = set()
    for provider in providers:
        provider_map = _as_mapping(provider)
        if provider_map is not None:
            provider_ids.add(provider_map.get("id"))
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
    if formatted:
        raise PrevisError(
            "Project validation failed",
            f"{len(formatted)} schema or semantic error(s) in project.yaml",
            status=422,
            type_slug="validation-error",
            instance=instance,
            extra={"errors": formatted},
        )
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
