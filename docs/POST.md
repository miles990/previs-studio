# Local repair and review

Run `previs-studio post project.yaml`. The command reads the current project and writes
`output/post.mp4`, individual films under `post_shots/`, PNGs under
`post_keyframes/` and `post_report.json`. Keep original footage outside the
output directory. A source of `previs` reuses the pack renderer's cache validation.
An external take can be relative to the project file. Use trusted local inputs.

## Repair a moving target

Copy the take beside the project. Match your shot durations to the edit and
use the ID of the affected shot. For a moving visor include a distinctive rim or
nearby texture in the initial crop. Pick a colour interval that excludes it.

```yaml
post:
  source: take.mp4
  ops:
    - id: amber
      type: recolor_mask
      shot: S01
      roi: [0.15, 0.28, 0.12, 0.10]
      track: true
      hsv_low: [80, 80, 80]
      hsv_high: [100, 255, 255]
      target_hsv: [18, 200, 255]
      preserve_value: true
      max_area_ratio: 0.02
```

1. Inspect the resized first frame. ROI coordinates are fractions of the full
   project canvas, ordered left, top, width, height, including letterbox bars.
2. Compare the three panels of `post_keyframes/S01.compare.png` at full size.
   Left is decoded input, middle is processed RGB and right is absolute
   per-channel difference multiplied by four, saturated at 255. This PNG
   samples one frame near the original shot midpoint, before lossy compression.
   The report identifies it by zero-based local `sample_frame`.
3. Play the exported movie and inspect the first frame, occlusions, reappearance,
   edges, motion and cuts. To revert, set `enabled: false` on that operation
   and run post again. Back up any output versions you want to keep first.

## Algorithms and limits

* Recolour uses OpenCV HSV (H 0–179, S/V 0–255), thresholding and a 3×3
  morphological opening. Unselected pixels retain their exact decoded RGB.
  A sum of channel deltas greater than 12 counts as visible change.
  The spill gate uses each frame's fraction of the **whole frame**.
* Text repair clips rendering to the ROI. With `inpaint: true`, a local
  luminance outlier mask and Telea interpolation clear old lettering while
  excluding a margin. Use a tight crop on a roughly uniform, front-facing
  sign. With `inpaint: false`, the full crop receives the specified fill.
  Text is scaled down to fit. Verify glyph support on the rendering host.
  Optional Tesseract on PATH checks the first applied ASCII crop in single-line
  mode. Missing or failed transcription is reported as unavailable.
* `track: true` on recolour or text and `mode: template` on overlays use the
  first crop as a fixed grayscale reference. Each frame is searched afresh
  with normalized correlation, so a lost object can return. Low texture
  (standard deviation below 4), scores below 0.65 and close competing peaks
  (gap below 0.05 outside the peak neighborhood) suppress the edit.
  Translation only. Scale, rotation, perspective, similar objects, occlusion
  and lighting changes may defeat tracking or cause false matches.
  For designed motion, keyframe overlay positions in local seconds.
* Enabled operations run in listed order within each shot. An extension
  emits a hold or animated crop after the current last frame. Later operations
  also see those new frames. Omitted shot IDs target the last shot.

## Reading the report

`ok` means the pipeline executed. Legacy `self_check` covers mechanical
checks such as spill, missing tracking, patch fit and change. A recolour with
zero matches can still satisfy the spill gate. Always check `content_warnings`
for no visible colour change, skipped frames and OCR mismatch. Inspect each
operation's `review_reasons`, `skipped_frames`, `zero_change_frames` and
`ocr` where applicable. `visual_review: required` means a person should
confirm the target, text, boundaries and timing. No semantic verifier runs.

## Timing, memory and publication

FFmpeg samples source timestamps at project FPS, scales to fit and pads
to the canvas. Each nonfinal shot consumes its duration rounded to frames.
The final shot takes the remaining footage. A shot with no frames fails.
Check `source_frames` against `frames` and verify short or long final takes.
Generators pass frames through one operation at a time into simultaneous shot
and film H.264 encoders. Image working memory depends on resolution, active
operators and codec buffers. Only summaries grow with shot count.

When present, the first source audio stream is cut at source frame boundaries,
converted to 48 kHz stereo PCM, padded with silence through extensions and
assembled before AAC encoding. Silent input remains silent. Only one track
is carried over. Check unusual stream start offsets and variable-rate takes
by ear. Allow disk space for staged movies, PNGs and approximately 11.5 MB
of PCM per minute plus the current audio segment. Staging finishes before
file replacement. The manifest is published last. Publication across many
files is not atomic. Avoid concurrent writers to the same output folder.

Run `pytest -q tests/test_post.py tests/test_post_stream.py tests/test_review_regressions.py`
to exercise decoded audio timing, interrupted input, masks, tracking and review sheets.

## Sloping signs

For a tilted plane, set `quad: [[0.25, 0.2], [0.8, 0], [1, 0.95], [0, 0.75]]` inside a patch_text operation. These are fractions of the ROI, clockwise from top left. A homography rectifies the plane for painting and projects the result back through a convex mask. Corners outside the mask keep exact input RGB values before encoding. Translation tracking carries the same shape. Split the shot if its perspective changes.

## Zoom and manual drift

For patch_text or recolor_mask with a manual ROI, add `roi_end` with another normalized rectangle to follow a predictable zoom. Each coordinate interpolates with smoothstep 3u² − 2u³ over shot fraction u, matching the draft camera. Do not combine this with template tracking. The legacy satellite example keeps the replacement inside the sign as it grows.

## Portal, beams and protected regions

Use these optional operations on a fresh Relay project, replacing the shot IDs for other films. Inspect the moving clip as well as the midpoint comparison. A shot comparison shows a frame from the source segment, so effects added only in the extension are visible when playing the tail.

```yaml
post:
  source: previs
  ops:
    - id: protect-windows
      type: recolor_mask
      shot: S01
      hsv_low: [0, 100, 100]
      hsv_high: [25, 255, 255]
      target_hsv: [108, 245, 255]
      exclude: [[0.1, 0.1, 0.2, 0.5]]
    - id: blue-gate
      type: tracked_overlay
      shot: S03
      overlay: portal
      mode: keyframed
      roi: [0.05, 0.1, 0.3, 0.65]
    - id: signal
      type: extend_shot
      shot: S04
      mode: hold
      seconds: 2
      overlay: beams
      origins: [[0.15, 0.78], [0.68, 0.7], [0.88, 0.78]]
      color: "#30DFFF"
```

- **Protection** uses screen-relative exclusion rectangles. Mask cleanup runs before exclusion. The report counts candidate pixels removed by the rectangles over all processed frames as `protected_pixels`, counting overlap once per frame. Protection applies to this operation only. Exclusion zones stay in screen space even if the target moves.
- **Portal** opens over 0.86 seconds of shot time. A rotating logarithmic field supplies depth cues. Angular harmonics give the rim animated highlights. Radius is in pixels. Without a radius the portal fills its aperture with room for glow. With an ROI the effect is bounded to that box around the current center. Explicit keyframed mode with only an ROI fixes the center there. Add position keyframes for a moving center, or choose template mode to follow a distinctive crop. Tracking uncertainty can suppress a frame. Inspect for flicker and foreground overlaps. No automatic depth occlusion is inferred.
- **Beams** originate from ordered [x,y] fractions of the final original frame, projecting upward. Successive origins ignite during the first 66% of the extension. Each has a travelling head, persistent core and lateral flare. The image and signals undergo the same pan and zoom. Choose hold for fixed screen placement. Aim for several frames per origin to see the sequence clearly.
