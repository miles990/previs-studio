"""Versioned capability manifest for CLI, MCP, and agent interop."""

from __future__ import annotations

__version__ = "0.3.0"
SCHEMA_VERSION = "1.0"


def get_manifest() -> dict:
    return {
        "name": "previs-studio",
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "license": "MIT",
        "local_first": True,
        "paid_apis": False,
        "interfaces": {
            "cli": "previs-studio",
            "mcp": "previs-studio-mcp",
            "desktop": "previs-home",
            "web": "previs-studio serve",
            "library": "previs_studio",
        },
        "commands": ["init", "validate", "previs", "pack", "post", "serve", "manifest"],
        "mcp_tools": [
            "init_project",
            "validate_project",
            "render_previs",
            "build_production_pack",
            "apply_post_ops",
            "get_manifest",
        ],
        "story": {"init": "--story", "engines": ["auto","rules","local"],
                  "actions": ["enter","search","discover","celebrate","rest"],
                  "duration_seconds": [5,60], "paid_calls": 0},
        "stage": {
            "actions": ["walk", "look", "repair", "hold"],
            "cuts": ["lonely", "tense", "warm"],
            "audio": "mono PCM16 LE 24000 Hz, up to 8 cues per shot",
            "prop": "static GLB first mesh primitive",
            "direction": "validate_project with shot and direction returns a proposal"
        },
        "camera_moves": ["static", "pan", "zoom", "orbit"],
        "post_ops": [
            {
                "type": "recolor_mask",
                "returns": ["changed_pixel_ratio", "spill_warning", "max_area_ratio"],
            },
            {
                "type": "patch_text",
                "returns": ["patched_pixel_ratio", "text"],
            },
            {
                "type": "tracked_overlay",
                "returns": ["track_mode", "mean_confidence", "frames"],
            },
            {
                "type": "extend_shot",
                "returns": ["added_frames", "added_seconds", "mode"],
            },
        ],
        "outputs": {
            "previs": ["output/previs.mp4", "output/keyframes/*.png", "output/previs_report.json"],
            "pack": [
                "output/production.zip",
                "output/pack/storyboard.pdf",
                "output/pack/production_pack.json",
                "output/pack/DIRECTOR_SHEET.md",
                "output/pack/keyframes/",
                "output/pack/references/",
            ],
            "post": ["output/post.mp4", "output/post_report.json"],
        },
        "errors": {
            "format": "RFC 9457 Problem Details",
            "media_type": "application/problem+json",
        },
        "compose_with": [
            {
                "tool": "video-gif-studio",
                "via": "files and CLI",
                "notes": "Hand previs MP4 or post MP4 to video-gif-studio for GIF/APNG/sprite export, timeline assembly, or QA. Keep project.yaml as the previs source of truth.",
            }
        ],
    }
