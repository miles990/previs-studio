# Last Light · the relay set

Run `previs-studio previs examples/relay/project.yaml` from the source tree. Watch without the HUD. In the opening six seconds the courier crosses a salt flat. At nine seconds the repair close-up begins. The probe should meet the red socket at 12.2 s, the socket turns mint, then the dish tilts. The final five seconds hold on the reply. At 24 fps the first lit frame starts at 12.2083 s.

## Direct a take

The set uses an optional per-shot mapping. A minimal example inside a shot is

```yaml
stage: {action: repair, cut: warm, lens: 50, yaw: 0, x: 0, pause: 0.5}
```

- `action` chooses walk, look, repair (default), or hold. Each action has its own camera path. Hold assumes the relay has already been connected. Action order is authored.
- `cut` chooses warm sunset, lonely blue negative space or tense red push-in. It affects distance, framing, light and drone pitch. Try changing S03 only.
- `lens` in mm uses a 36 mm horizontal sensor. Increasing it magnifies the scene without moving the camera. `yaw` adds degrees to the camera arc. Check edges after either change.
- `x` offsets the courier in metres. Keep near zero for reach. Extreme distances can stretch the arm.
- `pause` adds seconds before the final thrust, capped at one quarter of the shot. Contact time in local seconds equals 0.45 × duration plus the capped pause. On the six-second repair, change 0.5 to 1.0 and compare the socket at local 3.2 s. The chime also moves. Keep repair shots around six seconds to leave room for release.
- Set top-level `assets.visor` to a quoted RGB hex colour to change the eyes, antenna and probe across shots.

## Rendering model

The set is a procedural rig in metre coordinates, with positive y up. The lens projects camera-space x and y using focal pixels = frame width × lens / 36, divided by positive camera depth. The head uses view-facing ellipses. Limbs are projected capsules. The dish is a sampled paraboloid rotating around its pivot. The painted sky and terrain use seeded procedural layers. OpenCV rasterises in authored order. This is a stylised perspective renderer with no depth buffer, general scene import, physical light transport or collision simulation. Large camera changes can reveal drawing-order errors. Stage shots own the composition and do not render legacy actor lists.

The probe is 0.4 m long. The wrist reaches a socket-relative target in two smooth steps, then retracts. The elbow lies on the perpendicular bisector of shoulder and wrist with offset sqrt(max(0, 0.47² − distance² / 4)). Contact, lamp, dish and chime share one event time. The event is scripted, so changing the geometry requires checking the visible intersection again.

The score generator streams mono 24 kHz PCM in blocks up to one second. Cumulative rounded video frame counts set each shot boundary. A seeded filtered noise bed, gait pulses, gliding motor tone and decaying oscillators follow action and cut. The muxer copies video, encodes AAC and replaces the movie only on success. Non-stage segments in a mixed score are silent.

Run `pytest tests/test_stage.py` to compare socket colour against a delayed take, check cut differences and measure the chime. Also inspect a full movement cycle, a close-up of contact and the hand withdrawing. Pixel tests cannot judge acting quality.

## Optional prop and focus

To add a static background prop, set `assets.model` to the base64 string of a self-contained GLB 2.0 file without a data URL prefix. On macOS copy the result of `base64 -i prop.glb`. The prop sits at x −1.9 m and z 2.5 m and is scaled to span 1.75 m along its longest axis. Use the wide opening shot to check visibility. Set `stage.focus` from 0 to 1 to soften the distant layer including the prop while keeping the relay and courier sharp. This is a two-plane approximation.

Export one baked mesh. Only the first primitive of the first mesh is read, including for GLB-based VRM files. Positions must be FLOAT VEC3. Optional indices are unsigned 8/16/32-bit. Materials, animations, textures, skins and scene transforms are ignored. The renderer shades faces from their normals and uses reciprocal depth interpolation per pixel to resolve visibility between triangles. The foreground rig draws over this layer.

Input limits are 4 MiB encoded, 256 KiB JSON, one embedded buffer, 6144 positions and 2048 triangles, with up to 12 million triangle bounding-box pixels per frame. Simplify or decimate the mesh if the budget is exceeded.
