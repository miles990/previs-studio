# Usage

Run `previs-home` for the local [film library](HOME.md). For CLI story creation try `previs-studio init ./fox --story "月球上的狐狸" --engine rules`. See [production handoff](PIPELINE.md).

## CLI

All commands accept `--json`. Success looks like `{"ok": true, "command": "...", "result": {...}}`. Failure is an RFC 9457 object (see [AGENT_MCP.md](AGENT_MCP.md)).

### init

```bash
previs-studio init ./my-film
previs-studio init ./last-light --relay --json
```

Writes a starter `project.yaml` and `output/`.

### validate

```bash
previs-studio validate project.yaml
previs-studio validate examples/satellite-robot/project.yaml --json
```

### previs

```bash
previs-studio previs project.yaml
previs-studio previs project.yaml --out ./renders --no-hud --json
```

Writes `previs.mp4`, `shots/*.mp4`, `keyframes/*.png`, `previs_report.json`.

### pack

```bash
previs-studio pack project.yaml --json
```

If previs is missing, pack renders it first. Never contacts a paid API.

### post

```bash
previs-studio post project.yaml --json
```

Reads `post.ops` and writes `post.mp4`, `post_keyframes/`, `post_report.json`.

### manifest

```bash
previs-studio manifest --json
```

### serve

```bash
previs-studio serve --project project.yaml --host 127.0.0.1 --port 18949
```

## Web UI

Follow [Director](DIRECTOR.md) for shot editing, proposals, import, review and restoration. The full film has audio if stage actions or sound cues are present. Isolated shot references are silent. Export saves first. Build a pack to obtain `output/production.zip`. See [Architecture](ARCHITECTURE.md) for its portable manifest.

### Render three treatments

From the checkout, use a fresh destination. The command writes three MP4s and a hidden working directory with per-cut project copies. Existing treatment files at that destination are replaced.

```sh
python tools/render_cuts.py examples/relay/project.yaml ./takes
```

Only shots with a [stage](STAGE.md) change appearance. All treatments share the same edit points. Use the timeline to choose individual treatments, change lengths and add cues. Read [POST](POST.md) before accepting automated repairs.

## Authoring `project.yaml`

Minimal valid document: `schema_version`, `project`, `output`, `shots`.

```yaml
schema_version: "1.0"
project:
  id: my-film
  title: My Film
output:
  width: 960
  height: 540
  fps: 24
  director_hud: true
shots:
  - id: S01
    duration: 3.0
    camera: {move: pan, from: {x: -20, y: 0, zoom: 1.0}, to: {x: 20, y: 0, zoom: 1.05}}
    beats:
      - {t: 0.0, label: Open}
    actors:
      - id: hero
        kind: robot
        label: Hero
        color: "#8FD4EA"
        accent: "#00E5FF"
        space: "2.5d"
        keyframes:
          - {t: 0.0, x: 0.2, y: 0.72, scale: 1.0}
          - {t: 3.0, x: 0.4, y: 0.70, scale: 1.05}
```

### Coordinates

- Entity `x`/`y` are normalized frame positions (`0`–`1` is on screen; values slightly outside are allowed for entrances).
- Camera `x`/`y` are pixel offsets applied after layout.
- `roi` is `[x, y, width, height]` in normalized 0–1 space.
- OpenCV HSV: `H` 0–179, `S`/`V` 0–255.

### Camera moves

| move | behavior |
| --- | --- |
| `static` | Hold `from` pose |
| `pan` | Ease `from.x/y` → `to.x/y` |
| `zoom` | Ease `from.zoom` → `to.zoom` |
| `orbit` | Lateral drift plus a gentle zoom breathe |

### Production pack block

```yaml
production_pack:
  takes_per_shot: 2
  default_provider: studio-mid
  providers:
    - {id: studio-mid, name: Example mid, usd_per_second: 0.07}
```

Replace the sample rates with the numbers from your vendor's current price sheet. Estimates are `duration_sum * takes_per_shot * usd_per_second`.

## Tuning post ops

Ops live under `post.ops` and run in order. Set `enabled: false` to skip one without deleting it.

### recolor_mask

```yaml
- id: recolor-visor
  type: recolor_mask
  shot: S01
  hsv_low: [80, 80, 80]
  hsv_high: [100, 255, 255]
  target_hsv: [18, 200, 255]
  roi: [0.05, 0.35, 0.55, 0.50]
  max_area_ratio: 0.08
  preserve_value: true
```

Workflow:

1. Sample the source color (eyedropper → RGB → OpenCV HSV).
2. Start with a tight range and an ROI around the subject.
3. Run `post --json` and read `changed_pixel_ratio`.
4. If `spill_warning` is true, shrink the range or ROI. Do not raise `max_area_ratio` to silence a real spill.

Cyan visors typically sit near H 80–100. Dusk oranges sit near H 10–25.

### patch_text

```yaml
- id: patch-sign
  type: patch_text
  shot: S02
  roi: [0.52, 0.42, 0.32, 0.16]
  text: "SATCOM-7"
  fill: "#3A2A1C"
  color: "#F4EFE6"
  font_size: 26
  inpaint: true
```

Nudge `roi` until the garbled glyphs are fully covered. Increase `font_size` until the replacement is readable at delivery resolution.

### tracked_overlay

Keyframed:

```yaml
- id: track-tool-glow
  type: tracked_overlay
  shot: S03
  mode: keyframed
  overlay: glow   # glow | ring | crosshair
  color: "#7CFFB2"
  radius: 16
  keyframes:
    - {t: 0.0, x: 0.46, y: 0.52}
    - {t: 3.0, x: 0.58, y: 0.48}
```

Template:

```yaml
- id: track-logo
  type: tracked_overlay
  shot: S03
  mode: template
  roi: [0.40, 0.40, 0.12, 0.12]
  overlay: ring
```

If `mean_confidence` is low, switch to keyframes or pick a higher-contrast ROI.

### extend_shot

```yaml
- id: extend-hold
  type: extend_shot
  shot: S04
  seconds: 1.25
  mode: pan_zoom   # hold | pan_zoom
  zoom_to: 1.14
  overlay: particles
```

Use this when a generated clip is short, not when the action itself is wrong.

## Library

```python
from previs_studio import validate_project, render_previs, build_production_pack, apply_post_ops

validate_project("project.yaml")
render_previs("project.yaml")
build_production_pack("project.yaml")
apply_post_ops("project.yaml")
```

## Example walkthrough

See [`examples/satellite-robot/`](../examples/satellite-robot/). After the three commands, `post_report.json` lists all four ops and the spill self-check.
