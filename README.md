# previs-studio

Local-first, AI-assisted video creation around **one diffable `project.yaml`**.

Block the film for free, hand a vendor-neutral pack to whichever model you choose, then surgically fix small defects without re-rolling the whole clip.

```mermaid
flowchart LR
  YAML["project.yaml<br/>schema 1.0"] --> PREVIS["1. Free programmatic previs<br/>local 2.5D MP4 + keyframes"]
  PREVIS --> PACK["2. Production pack<br/>prompts, stills, cost table"]
  PACK --> GEN["Optional paid generation<br/>any vendor, your keys"]
  GEN --> POST["3. Local frame-level post<br/>recolor, text, track, extend"]
  PREVIS --> POST
  POST --> OUT["post.mp4 + diagnostics"]
```

## Why it exists

AI video is expensive when every small miss (wrong visor color, garbled sign, missing glow, short tail) forces a full re-roll. `previs-studio` splits the work:

1. **Free programmatic previs** — a local animated storyboard with camera moves, named actors/props, beats, and an optional director HUD.
2. **Platform-agnostic production pack** — keyframes, reference clips, structured shot prompts, and transparent per-second cost estimates from a rate table you control. The tool never calls paid APIs.
3. **Free local post-production** — declarative, reproducible ops in the same YAML: masked recolor with spill self-check, text patch, tracked overlay, shot tail extension.

Humans, the CLI, the Web UI, and AI agents all edit the same file.

## 30-second quickstart

### Humans (CLI)

```bash
# Prerequisites: Python 3.11+, ffmpeg on PATH
pip install -e .

previs-studio init ./my-film
cd my-film
previs-studio validate --json
previs-studio previs
previs-studio pack
previs-studio serve
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Edit YAML, click **Render Previs**, **Build Pack**, **Run Post**.

### Humans (example)

```bash
previs-studio previs examples/satellite-robot/project.yaml
previs-studio pack examples/satellite-robot/project.yaml
previs-studio post examples/satellite-robot/project.yaml
previs-studio serve --project examples/satellite-robot/project.yaml
```

### AI agents (MCP + skill)

```bash
pip install -e .
# Point the client at the stdio server:
#   command: previs-studio-mcp
```

Copy [`SKILL.md`](SKILL.md) into the agent's skill directory. Full client configs: [`docs/AGENT_MCP.md`](docs/AGENT_MCP.md).

## Example output

The satellite-robot example is a four-shot dusk storyboard: ridge approach, service sign, feed reseat, hold on dish.

After `previs` + `post`, inspect:

- `examples/satellite-robot/output/previs.mp4`
- `examples/satellite-robot/output/keyframes/`
- `examples/satellite-robot/output/pack/DIRECTOR_SHEET.md`
- `examples/satellite-robot/output/post.mp4`
- `examples/satellite-robot/output/post_report.json` (`spill_warning`, ratios, track confidence)

Preview stills and MP4s from the example live in [`examples/satellite-robot/preview/`](examples/satellite-robot/preview/).

| Previs S01 | Post S01 (visor recolor) |
| --- | --- |
| ![Previs ridge approach](examples/satellite-robot/preview/previs_S01.png) | ![Post visor recolor](examples/satellite-robot/preview/post_S01.png) |

| Previs S02 | Post S02 (sign patch) |
| --- | --- |
| ![Previs service sign](examples/satellite-robot/preview/previs_S02.png) | ![Post SATCOM-7 patch](examples/satellite-robot/preview/post_S02.png) |

## Interfaces

| Surface | Entry | Notes |
| --- | --- | --- |
| CLI | `previs-studio` | `init` `validate` `previs` `pack` `post` `serve` `manifest` · `--json` · RFC 9457 errors |
| MCP | `previs-studio-mcp` | stdio tools for agents |
| Web UI | `previs-studio serve` | YAML editor, live validation, side-by-side previs/post, cost table |
| Library | `import previs_studio` | Same engines the CLI calls |

## Documentation

- [Architecture and principles](docs/ARCHITECTURE.md)
- [Install and deploy](docs/INSTALL_AND_DEPLOY.md) (macOS, Linux, Windows, Docker, LAN, Tailscale)
- [Usage: CLI, Web UI, YAML, post ops](docs/USAGE.md)
- [Agents, MCP, RFC 9457, manifest](docs/AGENT_MCP.md)

## Develop

```bash
pip install -e ".[dev]"
pytest
```

MIT licensed. No accounts, no vendor lock-in, no paid calls.
