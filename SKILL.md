---
name: previs-studio
description: Drive local-first previs, production packs, and frame-level post-production from a single project.yaml. Use when blocking AI video, estimating per-second cost, or surgically fixing clip defects without a full re-roll.
---

# previs-studio

For interactive use start `previs-home` and use its printed loopback URL. See docs/PIPELINE.md for shot pacing, production handoff and review. Do not assume a fixed port or send media to providers.

Local-first tool for AI video creators. One diffable `project.yaml` (`schema_version: "1.0"`) is the source of truth for humans and agents.

Never call paid video APIs from this skill. Previs, pack cost tables, and post ops are local and free. Spending on a vendor is a separate, explicit user decision.

## When to use

- Block camera, staging, and beats before any paid generation
- Export a platform-agnostic production pack (keyframes, prompts, director sheet, cost table)
- Fix small defects: color spill, garbled signs, missing glow, short tails
- Hand the resulting MP4 to another local tool such as `video-gif-studio`

## Setup

```bash
pip install previs-studio   # after publish; until then: pip install -e .
ffmpeg must be on PATH
previs-studio manifest --json
```

MCP stdio server: `previs-studio-mcp`

## Agent loop

1. `init` or open `project.yaml`
2. Edit YAML, then `validate --json`. On failure, read the RFC 9457 problem (`type`, `title`, `status`, `detail`, `errors`) and patch the YAML.
3. `previs --json` → inspect `output/previs.mp4` and keyframes
4. `pack --json` → read `DIRECTOR_SHEET.md` and cost table; do not generate paid video unless the user authorizes spend
5. After footage exists, write declarative `post.ops` and `post --json`
6. If `spill_warning` is true, tighten `hsv_*`, `roi`, or `max_area_ratio` and re-run. Do not ignore spill.

## CLI

Every subcommand accepts `--json`. Failures print RFC 9457 Problem Details.

```bash
previs-studio init ./my-film --json
previs-studio validate project.yaml --json
previs-studio previs project.yaml --json
previs-studio pack project.yaml --json
previs-studio post project.yaml --json
previs-studio manifest --json
previs-studio serve --project project.yaml
```

## MCP tools

`init_project`, `validate_project`, `render_previs`, `build_production_pack`, `apply_post_ops`, `get_manifest`

Tool errors set `isError: true` and return an RFC 9457 object in `structuredContent`.

## Post ops

| type | purpose | watch |
| --- | --- | --- |
| `recolor_mask` | HSV + optional ROI recolor | `changed_pixel_ratio`, `spill_warning` |
| `patch_text` | cover/inpaint + crisp type | `patched_pixel_ratio` |
| `tracked_overlay` | keyframed or template glow/ring | `mean_confidence` |
| `extend_shot` | hold or pan-zoom tail | `added_seconds` |

## Composition

Keep `project.yaml` as previs truth. Pass `output/previs.mp4` or `output/post.mp4` to `video-gif-studio` (or any ffmpeg pipeline) for GIF/APNG/sprite export. Do not rewrite vendor-specific prompt dialects into `project.yaml`; put vendor notes in the production pack consumer, not the schema.

## Director 0.2

- Start an isolated example with `previs-studio init ./film --relay`. Keep existing projects intact.
- Use `validate_project` with optional shot and direction for a read-only proposal. Inspect every changed field before editing. On a repair shot align Contact with 0.45 × duration plus min(pause, 0.25 × duration).
- Check motion on both sides of contact, listen to the exported film, compare unchanged shots, and examine repair comparison PNGs. Report content warnings and uncertainty even if self_check passes.
- Deliver the portable production.zip only after checking for private embedded models and recordings. Keep imported takes and history local.
