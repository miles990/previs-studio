from __future__ import annotations

from pathlib import Path

import pytest
import yaml

MINI_PROJECT = {
    "schema_version": "1.0",
    "project": {
        "id": "mini-previs",
        "title": "Mini Previs",
        "description": "Tiny fixture for automated tests.",
        "created": "2026-01-01",
    },
    "output": {"width": 320, "height": 180, "fps": 8, "director_hud": True},
    "scene": {
        "lighting": "dusk",
        "palette": {
            "sky": "#1B2744",
            "horizon": "#E08A3C",
            "ground": "#2A2218",
            "accent": "#00E5FF",
            "fill": "#C45C26",
            "ink": "#F4EFE6",
        },
    },
    "shots": [
        {
            "id": "S01",
            "title": "Approach",
            "duration": 1.0,
            "camera": {"move": "pan", "from": {"x": -8, "y": 0, "zoom": 1.0}, "to": {"x": 8, "y": 0, "zoom": 1.0}},
            "beats": [{"t": 0.0, "label": "Open"}, {"t": 0.5, "label": "Move"}],
            "actors": [
                {
                    "id": "bot",
                    "kind": "robot",
                    "label": "Bot",
                    "color": "#B7C3CE",
                    "accent": "#00E5FF",
                    "keyframes": [
                        {"t": 0.0, "x": 0.25, "y": 0.74, "scale": 1.0},
                        {"t": 1.0, "x": 0.40, "y": 0.72, "scale": 1.05},
                    ],
                }
            ],
            "props": [
                {
                    "id": "sign",
                    "kind": "sign",
                    "label": "Sign",
                    "text": "S4T",
                    "color": "#3A2A1C",
                    "accent": "#E08A3C",
                    "keyframes": [{"t": 0.0, "x": 0.72, "y": 0.70, "scale": 1.0}],
                }
            ],
        },
        {
            "id": "S02",
            "title": "Hold",
            "duration": 1.0,
            "camera": {"move": "static", "from": {"x": 0, "y": 0, "zoom": 1.05}},
            "beats": [{"t": 0.0, "label": "Hold"}],
            "actors": [
                {
                    "id": "bot",
                    "kind": "robot",
                    "label": "Bot",
                    "color": "#B7C3CE",
                    "accent": "#00E5FF",
                    "keyframes": [{"t": 0.0, "x": 0.45, "y": 0.74, "scale": 1.1}],
                }
            ],
            "props": [
                {
                    "id": "dish",
                    "kind": "dish",
                    "label": "Dish",
                    "color": "#C5CED8",
                    "accent": "#E08A3C",
                    "keyframes": [{"t": 0.0, "x": 0.70, "y": 0.68, "scale": 1.0}],
                }
            ],
        },
    ],
    "production_pack": {
        "takes_per_shot": 2,
        "default_provider": "generic-mid",
        "providers": [
            {"id": "generic-low", "name": "Generic low", "usd_per_second": 0.02},
            {"id": "generic-mid", "name": "Generic mid", "usd_per_second": 0.05},
        ],
    },
    "post": {
        "source": "previs",
        "ops": [
            {
                "id": "recolor-visor",
                "type": "recolor_mask",
                "shot": "S01",
                "hsv_low": [80, 80, 80],
                "hsv_high": [100, 255, 255],
                "target_hsv": [18, 200, 255],
                "roi": [0.05, 0.35, 0.55, 0.50],
                "max_area_ratio": 0.12,
            },
            {
                "id": "patch-sign",
                "type": "patch_text",
                "shot": "S01",
                "roi": [0.55, 0.42, 0.35, 0.18],
                "text": "SATCOM-7",
                "fill": "#3A2A1C",
                "color": "#F4EFE6",
                "font_size": 16,
            },
            {
                "id": "track-glow",
                "type": "tracked_overlay",
                "shot": "S02",
                "mode": "keyframed",
                "overlay": "glow",
                "color": "#7CFFB2",
                "radius": 10,
                "keyframes": [{"t": 0.0, "x": 0.48, "y": 0.52}, {"t": 1.0, "x": 0.50, "y": 0.50}],
            },
            {
                "id": "extend-hold",
                "type": "extend_shot",
                "shot": "S02",
                "seconds": 0.5,
                "mode": "pan_zoom",
                "zoom_to": 1.1,
                "overlay": "particles",
            },
        ],
    },
}


def write_project(directory: Path, data: dict | None = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "project.yaml"
    path.write_text(yaml.safe_dump(data or MINI_PROJECT, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def mini_project(tmp_path: Path) -> Path:
    return write_project(tmp_path / "mini")
