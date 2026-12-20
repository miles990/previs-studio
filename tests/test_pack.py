from __future__ import annotations

import json
from pathlib import Path

from previs_studio.pack import build_production_pack, estimate_costs
from previs_studio.project import load_project
from previs_studio.previs import render_previs


def test_production_pack_export(mini_project: Path):
    out = mini_project.parent / "output"
    render_previs(mini_project, out)
    report = build_production_pack(mini_project, out)
    pack_dir = Path(report["pack_dir"])
    assert (pack_dir / "production_pack.json").is_file()
    assert (pack_dir / "DIRECTOR_SHEET.md").is_file()
    payload = json.loads((pack_dir / "production_pack.json").read_text(encoding="utf-8"))
    assert payload["paid_api_calls"] == 0
    assert payload["vendor_lock_in"] is False
    assert len(payload["shots"]) == 2
    assert payload["shots"][0]["prompt"]
    assert list((pack_dir / "keyframes").glob("*.png"))
    assert (pack_dir / "references" / "previs.mp4").is_file()
    sheet = (pack_dir / "DIRECTOR_SHEET.md").read_text(encoding="utf-8")
    assert "Director Sheet" in sheet
    assert "USD / s" in sheet


def test_cost_estimates_use_rate_table(mini_project: Path):
    project = load_project(mini_project)
    costs = estimate_costs(project)
    mid = next(row for row in costs["providers"] if row["id"] == "generic-mid")
    # 2.0 timeline seconds * 2 takes * $0.05
    assert mid["estimated_usd"] == 0.2
    assert costs["billed_seconds"] == 4.0


def test_relocate_clean_pack(mini_project):
    import zipfile
    import shutil
    import cv2
    from tests.conftest import write_project
    data = load_project(mini_project)
    data["output"]["director_hud"] = True
    write_project(mini_project.parent, data)
    result = build_production_pack(mini_project)
    root = mini_project.parent / "moved"
    with zipfile.ZipFile(result["archive"]) as archive:
        archive.extractall(root)
    shutil.rmtree(mini_project.parent / "output")
    doc = json.loads((root / "production_pack.json").read_text())
    assert not doc["output"]["director_hud"]
    assert (root / "storyboard.pdf").read_bytes().startswith(b"%PDF")
    for name in doc["references"] + doc["keyframes"]:
        assert not Path(name).is_absolute()
        assert cv2.VideoCapture(str(root / name)).read()[0]
