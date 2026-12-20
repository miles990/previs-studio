"""Platform-agnostic production pack: keyframes, prompts, director sheet, cost table."""

from __future__ import annotations

import json
import shutil
import zipfile

from PIL import Image
from previs_studio.continuity import notes
from pathlib import Path
from typing import Any

from previs_studio.errors import PrevisError
from previs_studio.paths import contained_path, require_safe_shot_id
from previs_studio.previs import digest, project_render_fingerprint, render_previs
from previs_studio.project import default_output_dir, load_project

DEFAULT_PROVIDERS = [
    {"id": "generic-low", "name": "Generic low", "usd_per_second": 0.02, "notes": "Placeholder rate. Replace with your vendor table."},
    {"id": "generic-mid", "name": "Generic mid", "usd_per_second": 0.05, "notes": "Placeholder rate. Replace with your vendor table."},
    {"id": "generic-high", "name": "Generic high", "usd_per_second": 0.12, "notes": "Placeholder rate. Replace with your vendor table."},
]


def _providers(project: dict[str, Any]) -> list[dict[str, Any]]:
    pack = project.get("production_pack") or {}
    providers = pack.get("providers") or DEFAULT_PROVIDERS
    return providers


def estimate_costs(project: dict[str, Any]) -> dict[str, Any]:
    pack = project.get("production_pack") or {}
    takes = int(pack.get("takes_per_shot") or 1)
    shots = []
    total_seconds = 0.0
    for shot in project["shots"]:
        duration = float(shot["duration"])
        total_seconds += duration
        shots.append({"id": shot["id"], "duration": duration, "billed_seconds": round(duration * takes, 3)})
    billed = total_seconds * takes
    rows = []
    for provider in _providers(project):
        rate = float(provider["usd_per_second"])
        rows.append(
            {
                "id": provider["id"],
                "name": provider["name"],
                "usd_per_second": rate,
                "takes_per_shot": takes,
                "timeline_seconds": round(total_seconds, 3),
                "billed_seconds": round(billed, 3),
                "estimated_usd": round(billed * rate, 4),
                "notes": provider.get("notes"),
            }
        )
    default_id = pack.get("default_provider") or (rows[0]["id"] if rows else None)
    return {
        "takes_per_shot": takes,
        "timeline_seconds": round(total_seconds, 3),
        "billed_seconds": round(billed, 3),
        "default_provider": default_id,
        "providers": rows,
        "shots": shots,
        "disclaimer": "Estimates use the rate table in project.yaml. previs-studio never calls paid generation APIs.",
    }


def shot_prompt(project: dict[str, Any], shot: dict[str, Any]) -> dict[str, Any]:
    camera = shot.get("camera") or {"move": "static"}
    lighting = shot.get("lighting") or (project.get("scene") or {}).get("lighting") or "dusk"
    actors = [
        {
            "id": a.get("id"),
            "kind": a.get("kind"),
            "label": a.get("label"),
            "space": a.get("space", "2.5d"),
        }
        for a in shot.get("actors") or []
    ]
    props = [
        {"id": p.get("id"), "kind": p.get("kind"), "label": p.get("label"), "text": p.get("text")}
        for p in shot.get("props") or []
    ]
    beats = shot.get("beats") or []
    authored = shot.get("prompt") or shot.get("title") or shot["id"]
    structured = (
        f"{authored} Camera: {camera.get('move', 'static')}. Lighting: {lighting}. "
        f"Duration: {shot['duration']}s. "
        f"Actors: {', '.join(a.get('label') or a.get('id') for a in shot.get('actors') or []) or 'none'}. "
        f"Props: {', '.join(p.get('label') or p.get('id') for p in shot.get('props') or []) or 'none'}."
    )
    if "story" in shot:
        st=shot["story"]
        structured = (f"{authored}. {st['hero_name']} ({st['hero']}) in {st['place']}. "
                      f"{st['action']} · {st['subject']} · {st['mood']}. {st['caption']}")
    if "stage" in shot:
        structured = f"{authored} Robot and relay. Stage: {json.dumps(shot['stage'])}. Duration: {shot['duration']}s."
    return {
        "shot": shot["id"],
        "title": shot.get("title"),
        "duration": shot["duration"],
        "camera": camera,
        "lighting": lighting,
        "beats": beats,
        "actors": actors,
        "props": props,
        "prompt": structured,
        "negative_prompt": "garbled text, extra limbs, watermark, logo, low-res, deformed dish, unreadable signage",
    }


def _previs_cache_valid(project: dict[str, Any], output: Path, report: dict[str, Any]) -> bool:
    if report.get("fingerprint") != project_render_fingerprint(project):
        return False
    mp4_path = contained_path(output, "previs.mp4")
    if not mp4_path.is_file() or digest(mp4_path) != report.get("digest"):
        return False
    if Path(report.get("mp4", "")).resolve() != mp4_path or not report.get("keyframes"):
        return False
    for item in report.get("keyframes") or []:
        key_path = Path(item.get("path", ""))
        try:
            resolved = key_path.resolve()
        except OSError:
            return False
        if not resolved.is_file() or not resolved.is_relative_to(output.resolve()):
            return False
        if item.get("digest") != digest(resolved):
            return False
    hashes = {item["id"]: item.get("digest") for item in report.get("shots", [])}
    for shot in project["shots"]:
        shot_id = require_safe_shot_id(shot["id"])
        clip = contained_path(output, "shots", f"{shot_id}.mp4")
        if not clip.is_file() or hashes.get(shot_id) != digest(clip):
            return False
    return True


def _ensure_previs(project_path: Path, project: dict[str, Any], output: Path) -> dict[str, Any]:
    report_path = contained_path(output, "previs_report.json")
    mp4_path = contained_path(output, "previs.mp4")
    if mp4_path.is_file() and report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except ValueError:
            report = {}
        try:
            if _previs_cache_valid(project, output, report):
                return report
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return render_previs(project_path, output)


def build_production_pack(
    project_path: str | Path,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    project_path = Path(project_path)
    project = load_project(project_path)
    output = Path(out_dir) if out_dir else default_output_dir(project_path)
    output.mkdir(parents=True, exist_ok=True)
    previs_report = _ensure_previs(project_path, project, output)

    clean = output
    if project["output"].get("director_hud", True) or any("story" in s for s in project["shots"]):
        clean = contained_path(output, "clean")
        previs_report = render_previs(project_path, clean, clean=True)

    pack_dir = contained_path(output, "pack")
    key_dir = contained_path(output, "pack", "keyframes")
    ref_dir = contained_path(output, "pack", "references")
    prompt_dir = contained_path(output, "pack", "prompts")
    for folder in (key_dir, ref_dir, prompt_dir):
        folder.mkdir(parents=True, exist_ok=True)

    copied_keys = []
    output_root = output.resolve()
    for item in previs_report.get("keyframes") or []:
        src = Path(item["path"]).resolve()
        if not src.is_file() or not src.is_relative_to(output_root):
            continue
        dest = contained_path(output, "pack", "keyframes", src.name)
        shutil.copy2(src, dest)
        copied_keys.append(str(dest))

    references = []
    previs_mp4 = Path(previs_report["mp4"]).resolve()
    if previs_mp4.is_file() and previs_mp4.is_relative_to(output_root):
        dest = contained_path(output, "pack", "references", "previs.mp4")
        shutil.copy2(previs_mp4, dest)
        references.append(str(dest))
    for shot in project["shots"]:
        shot_id = require_safe_shot_id(shot["id"])
        shot_mp4 = contained_path(clean, "shots", f"{shot_id}.mp4")
        if shot_mp4.is_file():
            dest = contained_path(output, "pack", "references", f"{shot_id}.mp4")
            shutil.copy2(shot_mp4, dest)
            references.append(str(dest))

    prompts = [shot_prompt(project, shot) for shot in project["shots"]]
    for item in prompts:
        shot_id = require_safe_shot_id(item["shot"])
        contained_path(output, "pack", "prompts", f"{shot_id}.json").write_text(
            json.dumps(item, indent=2), encoding="utf-8"
        )
        contained_path(output, "pack", "prompts", f"{shot_id}.txt").write_text(
            item["prompt"] + "\n", encoding="utf-8"
        )

    costs = estimate_costs(project)
    pages = []
    for prompt, shot in zip(prompts, project["shots"]):
        keys = [f"keyframes/{Path(k['path']).name}" for k in previs_report["keyframes"]
                if k["shot"] == shot["id"]]
        prompt.update(first=keys[0], last=keys[-1], motion=shot,
                      reference=f"references/{shot['id']}.mp4")
        with Image.open(pack_dir / keys[len(keys)//2]) as image:
            image.thumbnail((960, 540))
            pages.append(image.convert("RGB"))
    pages[0].save(contained_path(output, "pack", "storyboard.pdf"), save_all=True, append_images=pages[1:])
    pack_doc = {
        "schema_version": project["schema_version"],
        "project": project["project"],
        "output": {**project["output"], "director_hud": False},
        "continuity": list(notes(project)),
        "assets": project.get("assets", {}),
        "scene": project.get("scene", {}),
        "fingerprint": project_render_fingerprint(project),
        "shots": prompts,
        "keyframes": ["keyframes/" + Path(x).name for x in copied_keys],
        "references": ["references/" + Path(x).name for x in references],
        "costs": costs,
        "reference_subtitles": False,
        "vendor_lock_in": False,
        "paid_api_calls": 0,
    }
    pack_json = contained_path(output, "pack", "production_pack.json")
    pack_json.write_text(json.dumps(pack_doc, indent=2), encoding="utf-8")

    lines = [
        f"# Director Sheet — {project['project']['title']}",
        "",
        project["project"].get("description") or "",
        "",
        f"- Project id: `{project['project']['id']}`",
        f"- Schema: `{project['schema_version']}`",
        f"- Resolution: {project['output']['width']}×{project['output']['height']} @ {project['output']['fps']} fps",
        f"- Timeline: {costs['timeline_seconds']} s across {len(project['shots'])} shots",
        "",
        "## Cost estimates (local rate table, no API calls)",
        "",
        "| Provider | USD / s | Takes | Billed seconds | Estimate (USD) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in costs["providers"]:
        lines.append(
            f"| {row['name']} (`{row['id']}`) | {row['usd_per_second']:.4f} | {row['takes_per_shot']} | {row['billed_seconds']} | {row['estimated_usd']:.4f} |"
        )
    lines += ["", costs["disclaimer"], "", "## Shots", ""]
    for item in prompts:
        lines += [
            f"### {item['shot']} — {item.get('title') or ''}",
            "",
            f"- Duration: {item['duration']} s",
            f"- Camera: `{(item.get('camera') or {}).get('move', 'static')}`",
            f"- Lighting: {item['lighting']}",
            f"- Prompt: {item['prompt']}",
            f"- Negative: {item['negative_prompt']}",
            "",
        ]
        if item.get("beats"):
            lines.append("Beats:")
            for beat in item["beats"]:
                lines.append(f"- t={beat['t']}: {beat['label']}")
            lines.append("")
    sheet = contained_path(output, "pack", "DIRECTOR_SHEET.md")
    sheet.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    if not copied_keys:
        raise PrevisError(
            "Production pack incomplete",
            "No keyframes were available to package.",
            status=500,
            type_slug="pack-error",
        )

    archive = contained_path(output, "production.zip")
    names = ["storyboard.pdf", "DIRECTOR_SHEET.md", "production_pack.json",
             *pack_doc["keyframes"], *pack_doc["references"]]
    names.extend(f"prompts/{item['shot']}.{ext}" for item in prompts for ext in ("json", "txt"))
    with zipfile.ZipFile(archive, "w") as bundle:
        for name in names:
            bundle.write(contained_path(pack_dir, name), name)
    return {
        "ok": True,
        "archive": str(archive),
        "pack_dir": str(pack_dir),
        "production_pack": str(pack_json),
        "director_sheet": str(sheet),
        "keyframes": copied_keys,
        "references": references,
        "costs": costs,
        "shot_count": len(prompts),
    }
