# Director workspace

Run `previs-studio serve --project path/to/project.yaml` on your own machine. Open the printed loopback address in a desktop browser. Keep the server private. To explore without replacing your film, start from a disposable copy.

## Direct a shot

1. Open **Relay**. This loads Last Light into the draft. Saving the demo or running a job replaces the current project after confirmation.
2. Select S03, then the Contact marker. Drag horizontally on the frame to change the robot's position, or vertically to change yaw. In legacy projects select an actor or prop in Direction, then drag to shift its path. Dragging commits on release.
3. Choose **Compare cuts**. The three frames share a playhead. Play, scrub, or step through a contact. **Use tense** changes this shot only. To mix a sequence, select a different cut on each shot. **Visor** and the optional GLB prop are shared across stage shots. The model field accepts a compact binary glTF up to 3 MiB raw, subject to the renderer's supported geometry. It does not import a character rig.
4. Enter `pause 1s, 45mm, warm` or `猶豫半秒，溫暖，45毫米` and preview. Inspect the listed changes and frames, then apply or close. This is a local command grammar. Only recognized changes appear. A pause targets the repair action. To change duration use `hold 5s`. Inspect the beats after changing actions, since existing beat names are preserved.
5. Use the arrows in the header to undo or redo within the tab. The most recent 80 edits are kept in memory. **History** loads an earlier saved file into the draft after a reload. **Save** persists the draft. Structured edits reserialize YAML and can remove formatting and comments. Advanced YAML can be edited and validated in the same workspace.

The monitor requests JPEG frames without the director HUD. It skips frames when rendering cannot keep pace. Audio and delivery timing should be checked in the exported video. The filmstrip previews a representative frame per shot. The timeline uses rounded frame counts at the project frame rate. Older preview responses are discarded if a newer frame was requested.

## Repair and deliver

Choose **Repair**. Use the previs or import a video with matching timing. An import writes a local file immediately. Undo changes the source selection but leaves that file in place. Draw a box on the subject in the source, then add a tracked effect. Set up tracking on the first frame of the shot. The selected box is normalized to the frame. Recolor defaults to cyan through blue, targeting amber. Edit OpenCV HSV triples as comma-separated integers. Draw another box to replace a region. Check for occlusions, edge spill and drift.

**Export** saves before each job. Render previs for real-time playback, build the production pack to download the ZIP, or run post to inspect comparisons and warnings. The cost table reflects the saved project at dialog opening. Disk previews may belong to an earlier edit. Rebuild after changes. Check the whole clip before approving any repair, including frames outside the comparison still.

## Browser regression

With a disposable server running and Playwright plus Chromium installed, run from the repository root

```sh
python tools/director_smoke.py http://127.0.0.1:8765
```

Use `--chrome /path/to/chromium` to select an existing executable. The smoke test exercises the draft, compare, history arrows, command proposal, repair selection and export dialog. It avoids saving and rendering jobs.

## Dialogue and cues

Use **Audio · shot mix** to add up to eight local files per shot. The browser decodes at 24 kHz, averages channels, trims to the shot length and embeds signed 16-bit little-endian mono PCM as base64 in `shots[].audio[].pcm`. Adjust Start in local seconds and linear Gain (0 to 2). The film mix adds overlapping samples, clips to full scale and stops each cue at the cut. Reduce gain if you hear distortion. Monitor audio on the full export. Isolated shot references are silent. The YAML, history and production ZIP include your recorded sound. Review these before sharing.
