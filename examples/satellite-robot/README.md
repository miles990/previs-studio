# Satellite robot example

A four-shot dusk previs of a repair robot working a satellite dish.

```bash
previs-studio validate examples/satellite-robot/project.yaml
previs-studio previs examples/satellite-robot/project.yaml
previs-studio pack examples/satellite-robot/project.yaml
previs-studio post examples/satellite-robot/project.yaml
```

Outputs land in `examples/satellite-robot/output/`:

- `previs.mp4` and `keyframes/`
- `pack/production_pack.json` and `pack/DIRECTOR_SHEET.md`
- `post.mp4` plus `post_report.json` with spill self-check metrics

The post ops demonstrate:

1. `recolor_mask` on the robot visor, with `max_area_ratio` spill detection
2. `patch_text` rewriting the weathered sign to `SATCOM-7`
3. `tracked_overlay` keyframed glow on the tool hand
4. `extend_shot` adding a 1.25 s pan-zoom tail with particles
