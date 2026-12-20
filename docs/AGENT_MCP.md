# Agents, MCP, and the interop contract

For `init_project`, supply a fresh directory, story text in `story` and `engine` set to `rules`, `auto` or `local`. See [planning constraints](PIPELINE.md). Desktop library endpoints are separate from MCP.

`previs-studio` is meant to be driven by people *and* coding agents. Both sides share `project.yaml`, `--json` / MCP structured results, and RFC 9457 errors.

## Install the skill

Copy [`SKILL.md`](../SKILL.md) to the agent's skill folder, for example:

```bash
mkdir -p ~/.claude/skills/previs-studio
cp SKILL.md ~/.claude/skills/previs-studio/SKILL.md
```

Cursor / Codex / other agents: place `SKILL.md` wherever that product loads project or user skills.

## MCP server

Entry point: `previs-studio-mcp`  
Module: `python -m previs_studio.mcp_server`  
Transport: stdio, newline-delimited JSON-RPC (MCP stdio).

Tools:

| Tool | Maps to |
| --- | --- |
| `init_project` | `previs-studio init` |
| `validate_project` | `validate` |
| `render_previs` | `previs` |
| `build_production_pack` | `pack` |
| `apply_post_ops` | `post` |
| `get_manifest` | `manifest` |

Successful `tools/call` results include `content[0].text` (pretty JSON) and `structuredContent`. Failures set `isError: true` and put an RFC 9457 object in `structuredContent`.

### Claude Code

`~/.claude.json` or project `.mcp.json`:

```json
{
  "mcpServers": {
    "previs-studio": {
      "command": "previs-studio-mcp"
    }
  }
}
```

If the binary is inside a venv:

```json
{
  "mcpServers": {
    "previs-studio": {
      "command": "/absolute/path/to/.venv/bin/previs-studio-mcp"
    }
  }
}
```

### Codex

In Codex MCP config:

```toml
[mcp_servers.previs-studio]
command = "previs-studio-mcp"
```

### Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "previs-studio": {
      "command": "previs-studio-mcp",
      "args": []
    }
  }
}
```

### Custom agents

Spawn the process, then:

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"custom","version":"0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_manifest","arguments":{}}}
```

Supported initialize versions include `2024-11-05`, `2025-03-26`, `2025-06-18`, and `2025-11-25`. The server echoes a supported client version when it can.

## RFC 9457 errors

CLI `--json` failures print a problem document to stdout and exit non-zero. The Web UI uses HTTP status + `application/problem+json`. MCP wraps the same object.

```json
{
  "type": "https://github.com/miles990/previs-studio/problems/validation-error",
  "title": "Project validation failed",
  "status": 422,
  "detail": "3 schema or semantic error(s) in project.yaml",
  "instance": "project.yaml",
  "errors": [
    {"path": "shots.0.camera.move", "message": "'dolly-zoom' is not one of ['static', 'pan', 'zoom', 'orbit']"}
  ]
}
```

Agents should:

1. Read `status` and `type`
2. Patch `project.yaml` using `errors[].path`
3. Re-validate
4. Never treat a problem document as a successful render

Common types: `validation-error`, `invalid-yaml`, `not-found`, `already-exists`, `missing-ffmpeg`, `invalid-op`, `encode-error`.

## Manifest contract

```bash
previs-studio manifest --json
```

or MCP `get_manifest`.

The manifest is versioned with the package (`version`) and the project schema (`schema_version`). It lists commands, MCP tools, camera moves, post ops and their diagnostic fields, output paths, and the RFC 9457 error format. Agents should call it once per session instead of hard-coding op names.

## Recommended agent loop

1. `get_manifest`
2. `validate_project`
3. Edit YAML (human or agent)
4. `validate_project` again
5. `render_previs` — inspect keyframes
6. `build_production_pack` — read costs; **stop and ask** before any paid generation
7. After footage exists, write `post.ops`, `apply_post_ops`
8. If `spill_warning` is true, tighten the mask and re-run

## Safety

- No paid API keys belong in `project.yaml`
- Do not invent schema fields
- Do not disable spill checks to force a pass
- `serve --host 0.0.0.0` has no auth; keep it on trusted networks

## Director workflow in 0.2

The six existing tool names remain stable. Pass `{"directory":"./film","relay":true}` to init_project for the packaged set. For a read-only decision call validate_project with these arguments.

```json
{"path":"film/project.yaml","shot":"S03","direction":"tense, pause 1s"}
```

Compare proposal.shot with the original. Apply accepted changes with the host file editor and validate again. Keep contact beats aligned with the [stage event](STAGE.md). Existing browser drafts need a reload after file edits. The grammar is deterministic. A host agent can reason about broader requests, generate YAML and inspect emitted frames. MCP provides no paid model or unrestricted project writer.

Inspect render_previs.reused and the actual MP4. Share the archive returned by build_production_pack after reviewing embedded assets and audio. Check apply_post_ops.visual_review, content_warnings, per-operation review_reasons and shot comparison images. A mechanical pass alone cannot establish visual success. See [repair semantics](POST.md).

See [local AI setup](DIRECTOR.md#optional-local-ai) for optional ai: requests. Proposal fields are bounded and must still be reviewed.
