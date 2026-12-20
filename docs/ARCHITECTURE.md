# Architecture

`previs-studio` is a local-first pipeline for AI video. The expensive step — asking a generative model for pixels — sits *outside* the tool. Everything that can be decided, previewed, estimated, or repaired on the creator's machine stays local and free.

## The re-roll cost problem

A typical AI video miss is small: a visor is the wrong cyan, a sign reads `S4T-C0M`, a glow never landed, a shot ends eight frames early. Re-rolling the whole clip pays the per-second rate again and often changes unrelated motion.

Three separations keep that cost from compounding:

1. **Programmatic previs is free.** Staging, camera, beats, and labels are rendered from `project.yaml` with Pillow, NumPy, OpenCV, and ffmpeg. Creators iterate until the blocking is right *before* any paid job.
2. **The production pack is platform-agnostic.** Keyframes, reference MP4s, structured prompts, and a cost table travel to Runway, Kling, Luma, a local model, or a future vendor. Rates live in YAML, not in a locked SDK. `previs-studio` never calls those APIs.
3. **Post-production is frame-local.** Declarative ops rewrite only the pixels that are wrong. A spill self-check catches "I recolored the warm window too" before the change ships.

The same `project.yaml` is the contract for the CLI, Web UI, MCP tools, and humans in git diffs.

## Data flow

```mermaid
flowchart TB
  subgraph source [Source of truth]
    YAML["project.yaml schema 1.0"]
    SCHEMA["project.schema.json"]
    YAML --> SCHEMA
  end

  subgraph engines [Local engines]
    PREVIS["previs.py<br/>2.5D renderer"]
    PACK["pack.py<br/>prompts + costs"]
    POST["post.py<br/>4 surgical ops"]
  end

  subgraph artifacts [Artifacts]
    PMP4["output/previs.mp4"]
    KEYS["output/keyframes/*.png"]
    PACKDIR["output/pack/"]
    POSTMP4["output/post.mp4"]
    REPORT["output/post_report.json"]
  end

  YAML --> PREVIS --> PMP4
  PREVIS --> KEYS
  PMP4 --> PACK
  KEYS --> PACK --> PACKDIR
  PMP4 --> POST
  YAML --> POST --> POSTMP4
  POST --> REPORT
```

## Module map

```mermaid
flowchart LR
  CLI["cli.py"] --> LIB
  MCP["mcp_server.py"] --> LIB
  WEB["serve.py + web/"] --> LIB
  subgraph LIB [previs_studio]
    SCH["schema.py"]
    PRJ["project.py"]
    PV["previs.py"]
    PK["pack.py"]
    PO["post.py"]
    FF["ffmpeg_util.py"]
    MAN["manifest.py"]
    ERR["errors.py RFC 9457"]
  end
  PV --> FF
  PO --> FF
```

| Module | Responsibility |
| --- | --- |
| `schema.py` | YAML load, JSON Schema Draft 2020-12, semantic checks (unique shot ids, beat/keyframe times, op shot refs) |
| `previs.py` | Perspective/2.5D frames, camera interpolation, HUD, keyframe stills, H.264 mux |
| `pack.py` | Copy stills/refs, emit prompts, `DIRECTOR_SHEET.md`, per-second estimates |
| `post.py` | Decode frames, apply ops in order, remux, structured diagnostics |
| `cli.py` | Subcommands, `--json`, problem details on failure |
| `mcp_server.py` | Newline-delimited JSON-RPC stdio MCP |
| `serve.py` | FastAPI + static studio UI |

## Schema principles

- `schema_version: "1.0"` is required and constant. Agents must not invent fields; `additionalProperties: false` on the core objects keeps diffs honest.
- Shots own duration, beats, camera (`static` / `pan` / `zoom` / `orbit`), actors, and props.
- Actors and props share an entity shape: `kind`, optional label/color/text, `space` of `2.5d` or `3d`, and keyframed `x,y,scale,rotation,opacity`.
- Production pack settings are a rate table, not a vendor client.
- Post ops are data. Re-running `post` on the same YAML and source frames is the reproducibility story.

## Previs rendering pipeline

1. Load and validate `project.yaml`.
2. For each shot, compute `round(duration * fps)` frames.
3. Ease camera pose with a smoothstep. Pan translates, zoom scales, orbit adds lateral drift plus a gentle breathe.
4. Draw a lighting-aware sky/ground (`dawn` `day` `dusk` `night` `studio`) and a perspective ground grid.
5. Sort actors and props by `y` (painter's order). Interpolate keyframes, apply depth scale `0.72 + 0.45*y`, then camera zoom/pan.
6. Draw named 2.5D puppets (`robot`, `human`, `dish`, `sign`, `crate`, `creature`, `custom`).
7. Optional director HUD: shot id, SMPTE-like timecode, current beat, camera move, beat ticks.
8. Pipe raw RGB frames to ffmpeg (`libx264`, `yuv420p`, `+faststart`).
9. Write beat/start/end PNG keyframes and per-shot MP4s.

`3d` in v0.1 is a staging label for the production pack (the prompt can say the actor is volumetric). The local previs remains a 2.5D puppet stage so it stays instant and dependency-light.

## Production pack

`pack` will render previs if `output/previs.mp4` is missing. It then:

- Copies keyframes and reference clips
- Writes per-shot JSON/TXT prompts built from title, camera, lighting, actors, props, and beats
- Writes `production_pack.json` with `paid_api_calls: 0`
- Writes `DIRECTOR_SHEET.md`
- Computes `estimated_usd = timeline_seconds * takes_per_shot * usd_per_second` for every provider row

Change the rate table when a vendor changes price. Do not add vendor SDKs to this package.

## Post-production mechanics

Source frames come from `post.source` (`previs` or a path to a generated clip). Frames are split by shot duration, ops run in listed order, shots are concatenated, ffmpeg remuxes H.264.

### `recolor_mask` and spill math

For each frame:

1. Convert RGB → BGR → HSV (OpenCV H is 0–179).
2. `mask = inRange(hsv, hsv_low, hsv_high)`.
3. If `roi` is set (`[x, y, w, h]` normalized), AND the mask with that rectangle.
4. Morphological open with a 3×3 kernel to drop speckles.
5. Write `target_hsv` hue/sat on masked pixels; keep value unless `preserve_value: false`.
6. Count pixels whose RGB L1 delta exceeds 12.

\[
\text{changed\_pixel\_ratio} = \frac{\sum \mathbf{1}[\Delta RGB > 12]}{N_{\text{pixels}} \cdot N_{\text{frames}}}
\]

`spill_warning` is true when `changed_pixel_ratio > max_area_ratio`. Warm dusk windows and horizon glow often share hue with "fix the jacket" ranges; the ratio is the agent-visible alarm.

### `patch_text`

ROI is optionally Telea-inpainted, then covered with `fill`, then crisp TrueType text is drawn centered. The report includes `patched_pixel_ratio`.

### `tracked_overlay`

- `keyframed`: interpolate normalized centers from YAML.
- `template`: crop the first-frame ROI and `matchTemplate` (`TM_CCOEFF_NORMED`) on later frames.

A glow, ring, or crosshair is alpha-composited at the track center. Template mode warns when mean confidence `< 0.35`.

### `extend_shot`

Append `round(seconds * fps)` frames from the last frame:

- `hold`: duplicate
- `pan_zoom`: Ken Burns crop toward `zoom_to`
- optional `particles` / `glow` overlay

## ffmpeg muxing

Both previs and post write raw `rgb24` frames to ffmpeg stdin. Output is silent H.264 — previs is a blocking tool, not a sound mix. Probe with ffprobe for codec, size, and duration.

## Interop with video-gif-studio and other tools

Composition is files and CLI, not a shared runtime:

```bash
previs-studio post examples/satellite-robot/project.yaml --json
# then, in a video-gif-studio checkout:
#   scripts/vgs.py make examples/satellite-robot/output/post.mp4 --out ./gif-run
```

Keep `project.yaml` as previs truth. Let `video-gif-studio` own GIF/APNG/sprite palettes, timeline assembly, and its own QA. Either tool can consume the other's MP4/PNG outputs.

## Error contract

Domain failures raise `PrevisError` and serialize as RFC 9457 Problem Details (`type`, `title`, `status`, `detail`, optional `instance` and `errors`). CLI `--json`, MCP `isError` payloads, and Web UI `application/problem+json` share that shape.

## What v0.1 deliberately leaves out

- Paid vendor clients
- Audio mixing
- Node-graph compositing
- Multi-user collaboration servers

Those belong in adjacent tools. This package stays a local, inspectable, diffable studio.
