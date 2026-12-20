# Previs Studio 0.3

先把鏡頭拍成能播放、能修改的動態預演。雙擊本機建好的 **Previs Studio.app**，按「試拍 15 秒衛星接力」，或輸入故事選「共同執導」。原始碼安裝後可執行 `previs-home`。請使用啟動時自動開啟的網址。

[觀看 Orbital Echo · 15 秒](examples/orbital-echo/preview/previs.mp4) · [Mac 組裝](docs/MAC.md) · [入門](docs/HOME.md) · [製作流程與原理](docs/PIPELINE.md) · [審片](docs/CONFORM.md) · [驗收](docs/ACCEPTANCE-03.md)

![前往天線、辨認故障、接通信號、陣列亮起](examples/orbital-echo/preview/shots.jpg)

## Single-project Director

Direct a scene locally, compare takes and repair footage from **one diffable `project.yaml`**.

![Last Light in the Director workspace](examples/relay/preview/hero.png)

Watch the 20-second film with sound in [warm](examples/relay/preview/last-light.mp4), [lonely](examples/relay/preview/lonely.mp4) or [tense](examples/relay/preview/tense.mp4). All three use the [same four shots](examples/relay/project.yaml). At 12.2 seconds the probe closes the circuit.

With Python 3.11+, FFmpeg and ffprobe installed, run from this checkout inside a virtual environment.

```sh
pip install -e .
previs-studio init ./first-cut --relay
previs-studio serve --port 18949 --project ./first-cut/project.yaml
```

Open the printed Director URL, choose **S03 → Contact → Compare cuts**. Adopt a cut, enter `pause 1s, 45mm` and preview. Uncheck the lens change to keep your framing. **Export** saves the project and renders the full movie with sound. Use **History** to revisit a saved version.

![Three synchronized frames](examples/relay/preview/three.png)

[Director guide](docs/DIRECTOR.md) · [Stage and rig](docs/STAGE.md) · [Repair](docs/POST.md) · [Acceptance record](docs/ACCEPTANCE.md)


Block the film for free, hand a vendor-neutral pack to whichever model you choose, then surgically fix small defects without re-rolling the whole clip.

```mermaid
flowchart LR
  YAML["project.yaml<br/>schema 1.0"] --> PREVIS["1. Free programmatic previs<br/>perspective stage or 2.5D storyboard"]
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
previs-studio serve --port 18949
```

Open the printed URL. Use Direction to change the shot. Open Export to render, package or run post. YAML remains available for advanced edits.

### Humans (example)

```bash
previs-studio previs examples/satellite-robot/project.yaml
previs-studio pack examples/satellite-robot/project.yaml
previs-studio post examples/satellite-robot/project.yaml
previs-studio serve --port 18949 --project examples/satellite-robot/project.yaml
```

### AI agents (MCP + skill)

```bash
pip install -e .
# Point the client at the stdio server:
#   command: previs-studio-mcp
```

Copy [`SKILL.md`](SKILL.md) into the agent's skill directory. Full client configs: [`docs/AGENT_MCP.md`](docs/AGENT_MCP.md).

## Legacy storyboard example

The satellite-robot example is a four-shot dusk storyboard: ridge approach, service sign, feed reseat, hold on dish.

After `previs` + `post`, inspect:

- `examples/satellite-robot/output/previs.mp4`
- `examples/satellite-robot/output/keyframes/`
- `examples/satellite-robot/output/pack/DIRECTOR_SHEET.md`
- `examples/satellite-robot/output/post.mp4`
- `examples/satellite-robot/output/post_report.json` (`spill_warning`, ratios, track confidence)

Historical 0.1 stills and MP4s from the example live in [`examples/satellite-robot/preview/`](examples/satellite-robot/preview/).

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
| Web UI | `previs-studio serve --port 18949` | Director monitor, shot timeline, comparisons, repair regions, estimates, YAML |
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
