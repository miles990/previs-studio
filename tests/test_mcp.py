from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from previs_studio.mcp_server import handle_message
from tests.conftest import write_project, MINI_PROJECT


def test_mcp_initialize_and_list_tools():
    init = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "0"},
            },
        }
    )
    assert init["result"]["serverInfo"]["name"] == "previs-studio"
    listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert names == [
        "init_project",
        "validate_project",
        "render_previs",
        "build_production_pack",
        "apply_post_ops",
        "get_manifest",
    ]


def test_mcp_tool_calls(tmp_path: Path):
    work = tmp_path / "mcp-proj"
    write_project(work, MINI_PROJECT)
    project = str(work / "project.yaml")
    validate = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "validate_project", "arguments": {"path": project}},
        }
    )
    assert validate["result"]["isError"] is False
    manifest = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "get_manifest", "arguments": {}},
        }
    )
    assert manifest["result"]["structuredContent"]["schema_version"] == "1.0"
    previs = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "render_previs", "arguments": {"path": project}},
        }
    )
    assert previs["result"]["isError"] is False
    pack = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "build_production_pack", "arguments": {"path": project}},
        }
    )
    assert pack["result"]["structuredContent"]["ok"] is True
    post = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "apply_post_ops", "arguments": {"path": project}},
        }
    )
    assert post["result"]["structuredContent"]["mp4"]


def test_mcp_stdio_roundtrip(tmp_path: Path):
    work = tmp_path / "stdio"
    write_project(work, MINI_PROJECT)
    messages = "\n".join(
        [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {},
                        "clientInfo": {"name": "pytest", "version": "0"},
                    },
                }
            ),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "validate_project", "arguments": {"path": str(work / "project.yaml")}},
                }
            ),
        ]
    )
    proc = subprocess.run(
        [sys.executable, "-m", "previs_studio.mcp_server"],
        input=messages + "\n",
        capture_output=True,
        text=True,
        check=False,
        cwd=str(work),
    )
    assert proc.returncode == 0
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    assert lines[0]["result"]["protocolVersion"] == "2025-06-18"
    assert any(t["name"] == "get_manifest" for t in lines[1]["result"]["tools"])
    assert lines[2]["result"]["isError"] is False


def test_direction_is_dry_run(tmp_path):
    from previs_studio.mcp_server import _call_tool
    _call_tool("init_project", {"directory":str(tmp_path),"relay":True})
    path = tmp_path / "project.yaml"
    before = path.read_bytes()
    result = _call_tool("validate_project", {"path":str(path),"shot":"S03","direction":"pause 1s"})
    assert result["structuredContent"]["proposal"]["shot"]["stage"]["pause"] == 1
    assert before == path.read_bytes()
