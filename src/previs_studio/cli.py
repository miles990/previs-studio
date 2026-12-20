"""previs-studio command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

from previs_studio.errors import PrevisError, problem
from previs_studio.manifest import get_manifest
from previs_studio.pack import build_production_pack
from previs_studio.post import apply_post_ops
from previs_studio.previs import render_previs
from previs_studio.project import init_project
from previs_studio.schema import validate_project


def _print_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")


def _emit_success(command: str, result: dict[str, Any], *, as_json: bool) -> int:
    if as_json:
        _print_json({"ok": True, "command": command, "result": result})
    else:
        sys.stdout.write(_human(command, result) + "\n")
    return 0


def _emit_error(err: PrevisError | Exception, *, as_json: bool, command: str) -> int:
    if isinstance(err, PrevisError):
        payload = err.to_problem()
        status = err.status
    else:
        payload = problem(
            "Internal error",
            str(err),
            status=500,
            type_slug="internal-error",
            extra={"command": command},
        )
        status = 500
    if as_json:
        _print_json(payload)
    else:
        sys.stderr.write(f"{payload['title']}: {payload['detail']}\n")
        if payload.get("errors"):
            for item in payload["errors"]:
                sys.stderr.write(f"  - {item.get('path')}: {item.get('message')}\n")
    return 1 if status < 500 else 2


def _human(command: str, result: dict[str, Any]) -> str:
    if command == "init":
        return f"Initialized {result['project']} {result.get('engine','')} {result.get('warning','')}".strip()
    if command == "validate":
        return (
            f"OK  {result['project_id']}  schema {result['schema_version']}  "
            f"{result['shot_count']} shots  {result['duration_seconds']}s"
        )
    if command == "previs":
        return f"Wrote {result['mp4']} ({result['frame_count']} frames, {len(result['keyframes'])} keyframes)"
    if command == "pack":
        default = result["costs"].get("default_provider")
        rows = {r["id"]: r for r in result["costs"]["providers"]}
        estimate = rows.get(default, next(iter(rows.values()), {})).get("estimated_usd")
        return f"Wrote {result['pack_dir']}  default estimate ${estimate}"
    if command == "post":
        warn = "  SPILL WARNING" if result.get("spill_warnings") else ""
        return (f"Wrote {result['mp4']}  mechanical self-check {result['self_check']}{warn}"
                f"  visual review required  content warnings {result['content_warnings']}")
    if command == "manifest":
        return json.dumps(result, indent=2)
    if command == "serve":
        return f"Serving {result.get('url')}"
    return json.dumps(result, indent=2)


def _add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Emit structured JSON (RFC 9457 on failure)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="previs-studio",
        description="Local-first previs, production packs, and frame-level post-production.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a starter project.yaml")
    p_init.add_argument("directory", nargs="?", default=".")
    p_init.add_argument("--story",default="",help="Describe an illustrated short film")
    p_init.add_argument("--engine",choices=["auto","local","rules"],default="auto")
    p_init.add_argument("--relay", action="store_true", help="Start from Last Light")
    p_init.add_argument("--force", action="store_true")
    _add_json(p_init)

    p_val = sub.add_parser("validate", help="Validate project.yaml against schema 1.0")
    p_val.add_argument("project", nargs="?", default="project.yaml")
    _add_json(p_val)

    p_pre = sub.add_parser("previs", help="Render a local programmatic previs MP4")
    p_pre.add_argument("project", nargs="?", default="project.yaml")
    p_pre.add_argument("--out", dest="out_dir")
    p_pre.add_argument("--no-hud", action="store_true")
    _add_json(p_pre)

    p_pack = sub.add_parser("pack", help="Build a platform-agnostic production pack")
    p_pack.add_argument("project", nargs="?", default="project.yaml")
    p_pack.add_argument("--out", dest="out_dir")
    _add_json(p_pack)

    p_post = sub.add_parser("post", help="Apply declarative local post-production ops")
    p_post.add_argument("project", nargs="?", default="project.yaml")
    p_post.add_argument("--out", dest="out_dir")
    _add_json(p_post)

    p_serve = sub.add_parser("serve", help="Launch the local visual Web UI")
    p_serve.add_argument("--project", default="project.yaml")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    _add_json(p_serve)

    p_man = sub.add_parser("manifest", help="Print versioned capabilities and supported ops")
    _add_json(p_man)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json", False))
    command = args.command
    try:
        if command == "init":
            result = init_project(args.directory, force=args.force, relay=args.relay, story=args.story, engine=args.engine)
        elif command == "validate":
            result = validate_project(args.project)
        elif command == "previs":
            hud = False if args.no_hud else None
            result = render_previs(args.project, args.out_dir, hud=hud)
        elif command == "pack":
            result = build_production_pack(args.project, args.out_dir)
        elif command == "post":
            result = apply_post_ops(args.project, args.out_dir)
        elif command == "manifest":
            result = get_manifest()
        elif command == "serve":
            from previs_studio.serve import run_server

            if as_json:
                result = {
                    "ok": True,
                    "url": f"http://{args.host}:{args.port}",
                    "project": str(Path(args.project).resolve()),
                    "note": "JSON mode prints the bind address, then the server starts.",
                }
                _print_json({"ok": True, "command": "serve", "result": result})
            run_server(project=args.project, host=args.host, port=args.port)
            return 0
        else:
            raise PrevisError("Unknown command", command, status=400, type_slug="unknown-command")
        return _emit_success(command, result, as_json=as_json)
    except PrevisError as exc:
        return _emit_error(exc, as_json=as_json, command=command)
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001
        return _emit_error(exc, as_json=as_json, command=command)


if __name__ == "__main__":
    raise SystemExit(main())
