# Rebuild acceptance ledger

User scope “照建議推薦大改 … 重構 引擎 全部完整的做 … 所有技術文件 說明 以及底層原理架構 … 每完成小目標commit+push”. Preserve v1 files, CLI, MCP, local operation, no paid generation. Each row requires receiver evidence, not merely implementation.

|ID|Original recommendation and observable counterexample|
|---|---|
|R1|Change HUD, shared assets or motion and run post/pack directly. Reject stale or interrupted renders. Reuse unaffected shots.|
|R2|Move pack without source. Resolve every reference, distinguish clean from director media, verify budget, camera, motion, storyboard and timing.|
|R3|20s original film, spatial lens/orbit/focus, lighting, rig, gaze, hesitation, contact before light, walk and reaction readable muted without HUD. Check audio sync. Evaluate reusable GLB/VRM assets and offline parity.|
|R4|Compare three cuts at same time, mix decisions, change one pause, save, reopen, undo. Inspect continuity across cuts.|
|R5|Browser from installed distribution. Select, drag, scrub, modify performance and camera, direct in words, reject unknown instructions, export without YAML. Retain advanced editing.|
|R6|Import footage, track and repair locally. Compare before/after, unaffected areas, audio, occlusion, spill, missed target, text accuracy and perspective, require human review for uncertainty.|
|R7|Bound long-video memory, exercise legacy interfaces, installation, Docker and agent usage. Update principles, contracts, limitations and commands.|
|R8|Publish each tested increment and verify remote ancestry. Record coverage and untested cases separately.|

## 0.2.0 receiver checks · 2026-12-20

macOS arm64, Python 3.12, FFmpeg, Chrome. Installed the wheel in a separate environment, started the packaged CLI outside the checkout and used a disposable project created with `init --relay`. The final source suite passed 45 tests. One Starlette TestClient deprecation warning remains. This is a self-test record.

|ID|Observed result and limits|
|---|---|
|R1|Changing HUD then calling post directly changed the film hash. An edit to S01 reused S02. A truncated clip and a damaged still were rebuilt. See test_previs.py and test_review_regressions.py.|
|R2|The relocation test removed the old output before decoding. The installed browser downloaded a ZIP. Reopened the final archive, read 12 PNGs and decoded the full film and four clips. Stage budget is an estimate.|
|R3|[Last Light](../examples/relay/preview/last-light.mp4) contains 480 frames at 24 fps and 20 s of AAC. Inspected the approach, gaze, reach, withdrawal and reply without HUD. Frame 292 shows red, frame 293 mint. Listened across contact. Automated checks measure the shifted chime and socket colour. The rig is specific to this scene. Static mesh props have a depth buffer. General skinned GLB/VRM animation, full scene import and Blender interchange remain outside this implementation.|
|R4|Rendered warm, lonely and tense films, inspected four matching times per film. In Chrome requested mood, pause and lens, unchecked mood and lens, saved and compared the four shots. Only S03 changed. Reloaded, restored the prior history entry, saved and compared the parsed project with its original. Continuity notes use authored metadata. No visual identity classifier.|
|R5|Ran tools/director_smoke.py against the installed server. Also exported previs, post and ZIP via the real dialog. With the configured local CLI, a Chinese hesitation request with a camera lock produced only pause 0.5 → 1.0. [Browser capture](../examples/relay/preview/proposal.png). The HTTP model adapter needs a compatible local endpoint and was not verified successfully here.|
|R6|Tested import through the API, missed colour, outside-mask equality before encoding, occlusion and reacquisition, audio across inserted holds, convex text patches and all 60 zoom frames. [Source, repaired frame and amplified difference](../examples/satellite-robot/preview/sign-review.png). OCR unavailable on this host. Template tracking estimates translation. Rotation and arbitrary perspective changes require authored corrections.|
|R7|An external 60 s 1080p24 solid-colour take with no ops processed 1,440 frames in 6.51 s at about 728 MiB peak RSS in the post worker benchmark. This does not predict textured multi-op performance. CLI, MCP, browser and wheel exercised. Docker runtime absent, Windows and Linux not tested here.|
|R8|Feature branches were pushed and merged. Check publication from a fetched checkout with `git merge-base --is-ancestor 8dec02a origin/main`. No paid generation, publication to a package index or deployment was performed.|

### Repeat the critical decision

Start the [Director walkthrough](DIRECTOR.md). On the S03 Contact marker, inspect the socket. Preview `pause 1s, 45mm, lonely`, retain only pause, and verify the red socket at the old contact time. Save and reopen. The Contact marker must move to 3.7 seconds within S03. Restore the previous saved file through History. Build and extract the production ZIP in another location. Play references/previs.mp4 with audio, then verify the first and last paths under each shot in production_pack.json. Review the complete film before external delivery.
