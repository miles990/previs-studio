"""Lightweight stdio MCP server for previs-studio (newline-delimited JSON-RPC)."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

from previs_studio.manifest import __version__
from previs_studio.errors import PrevisError
from previs_studio.manifest import get_manifest
from previs_studio.pack import build_production_pack
from previs_studio.post import apply_post_ops
from previs_studio.previs import render_previs
from previs_studio.project import init_project
from previs_studio.schema import validate_project

PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "init_project",
        "description": "Create a starter project.yaml in a directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Target directory", "default": "."},
                "story": {"type":"string","maxLength":2000},
                "engine": {"enum":["auto","rules","local"]},
                "relay": {"type":"boolean", "default":False},
                "force": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "validate_project",
        "description": "Validate project.yaml against schema_version 1.0.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "project.yaml"},
                "direction": {"type": "string", "description": "Return a dry-run proposal, e.g. tense, pause 1s"},
                "shot": {"type": "string", "description": "Shot ID required with direction"}
            },
        },
    },
    {
        "name": "render_previs",
        "description": "Render a free local programmatic previs MP4 and PNG keyframes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "project.yaml"},
                "out_dir": {"type": "string"},
                "hud": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "build_production_pack",
        "description": "Extract keyframes, prompts, director sheet, and local cost estimates. Never calls paid APIs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "project.yaml"},
                "out_dir": {"type": "string"},
            },
        },
    },
    {
        "name": "apply_post_ops",
        "description": "Apply declarative local post ops and return structured diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "project.yaml"},
                "out_dir": {"type": "string"},
            },
        },
    },
    {
        "name": "get_manifest",
        "description": "Return versioned capabilities, supported ops, and schema version.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _tool_result(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    text = json.dumps(payload, indent=2)
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": payload,
        "isError": is_error,
    }


def _call_tool(name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if name == "init_project":
            result = init_project(args.get("directory") or ".", force=bool(args.get("force")), relay=bool(args.get("relay")), story=args.get("story",""), engine=args.get("engine","auto"))
        elif name == "validate_project":
            from .direct import direct
            from .project import load_project
            path = args.get("path") or "project.yaml"
            result = validate_project(path)
            if args.get("direction"):
                project = load_project(path)
                index = next((i for i,s in enumerate(project["shots"]) if s["id"] == args.get("shot")), None)
                if index is None:
                    raise PrevisError("Unknown shot", "Specify a shot ID for direction", status=422)
                proposal = direct(project, index, args["direction"])
                result["proposal"] = {"changes":proposal["changes"],"shot":proposal["project"]["shots"][index]}
        elif name == "render_previs":
            hud = args.get("hud")
            result = render_previs(args.get("path") or "project.yaml", args.get("out_dir"), hud=hud)
        elif name == "build_production_pack":
            result = build_production_pack(args.get("path") or "project.yaml", args.get("out_dir"))
        elif name == "apply_post_ops":
            result = apply_post_ops(args.get("path") or "project.yaml", args.get("out_dir"))
        elif name == "get_manifest":
            result = get_manifest()
        else:
            raise PrevisError("Unknown tool", f"No MCP tool named {name}", status=404, type_slug="unknown-tool")
        return _tool_result(result)
    except PrevisError as exc:
        return _tool_result(exc.to_problem(), is_error=True)
    except Exception as exc:  # noqa: BLE001
        problem = PrevisError("Internal error", str(exc), status=500, type_slug="internal-error").to_problem()
        return _tool_result(problem, is_error=True)


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    msg_id = message.get("id")
    if method == "notifications/initialized" or (method and method.startswith("notifications/") and msg_id is None):
        return None
    if method == "initialize":
        requested = (message.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION
        version = requested if requested in SUPPORTED_PROTOCOLS else PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "previs-studio", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        result = _call_tool(params.get("name"), params.get("arguments") or {})
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_message(stdin) -> dict[str, Any] | None:
    line = stdin.readline()
    if line == "":
        return None
    line = line.strip()
    if not line:
        return _read_message(stdin)
    return json.loads(line)


def serve_stdio() -> None:
    stdin = sys.stdin
    stdout = sys.stdout
    while True:
        try:
            message = _read_message(stdin)
        except json.JSONDecodeError as exc:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}) + "\n")
            stdout.flush()
            continue
        if message is None:
            break
        response = handle_message(message)
        if response is not None:
            stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            stdout.flush()


def main() -> None:
    serve_stdio()


if __name__ == "__main__":
    main()
