# Previs Studio 0.3 · architecture

See [the library and production pipeline](PIPELINE.md) for the application layers, timing policies and handoff.

## One project, three visual paths

The v1.0 schema is additive. Existing actor and prop lists use the original Pillow storyboard path. A shot with `stage` uses the perspective set in [STAGE](STAGE.md). A story shot uses illustrated layers or a photo camera. All paths return RGB images through `render_frame`. The optional HUD is composited last. The browser calls this function on draft data, so the camera math, posing and lighting used to decide a cut also produce the encoded film. A JPEG preview can differ in compression and timing from H.264.

We chose one local Python renderer to keep headless use and interactive preview aligned. The stage has a fixed articulated character and set. It uses perspective projection, a two-link arm solver, shared shot events and a depth-buffered prop layer. There is no Blender dependency or general character importer. For a new set, provide the same time-to-RGB contract, add its authored fields to the schema, include its dependencies in the render key and verify both paths at identical times.

```mermaid
flowchart LR
  UI[Director draft] -->|JSON| F[render_frame]
  UI -->|validate and save| Y[project.yaml]
  A[CLI and MCP] --> Y
  Y --> V[Validated document]
  V --> F
  F --> S[Shot H.264 cache]
  S --> C[Concat + sound]
  C --> M[previs.mp4]
  V --> P[HUD-free references + shot metadata]
  P --> Z[production.zip]
  M --> D[Streaming post]
  I[Imported take] --> D
  D --> R[post.mp4 + comparisons + diagnostics]
```

## State and decisions

The browser keeps the draft, playhead, edit snapshots and pending demo flag. A direction proposal operates on a deep copy. The local grammar recognizes specific mood, lens, timing and yaw expressions. Unrecognized words in a mixed request are ignored. Verify the listed fields before acceptance. Each checkbox selects a field. Changing duration rescales beat and legacy motion times. The repair contact is recomputed from the accepted pause and length. Other shots stay intact. The optional ai: prefix uses a local structured proposal adapter with no tools. See [Director](DIRECTOR.md) for configuration. A reasoning agent can propose broader edits through [MCP](AGENT_MCP.md) and file tools.

The browser checks the original YAML against disk before saving. The server validates, copies the prior document into `.previs-studio/<filename>/history` and replaces the project using a sibling temporary file. History lists the most recent 20 copies. Older copies remain on disk. Single-process locking serializes Web saves and render jobs. This does not coordinate multiple servers, CLI processes or editors. Use one writer per project. Structured edits can remove YAML comments.

## Timing and reuse

Each shot owns max(1, round(duration × fps)) frames. Local time is frame index divided by fps. The cumulative frame offset drives HUD timecode and score boundaries. Beat stills use the first sample at or after the beat, clamped to the last encoded frame. Budget calculations use authored seconds. Keep beat spacing at least one frame and use even pixel dimensions for H.264 4:2:0.

The project fingerprint hashes canonical JSON of engine revision, output including effective HUD, shared assets, scene and shots. Provider prices and post operations are independent. The per-shot key excludes recorded sound and adds the global start frame when the HUD shows timecode. The renderer verifies each reusable clip's SHA-256 and stream-copies ordered clips using FFmpeg concat. The full timeline is muxed with a score when applicable. Isolated shots are silent. Keyframes are recreated on explicit render. A changed rate table can reuse visuals.

Pack and post share the source check. The report must match the current project, full MP4, stills and individual clips. On a miss the renderer uses valid shot entries. An interrupted render may leave a mix of file generations, so use the validated entry points. Digests detect accidental changes, not malicious edits. After changing pixel generation code bump the engine key. Delete derived output to force a fresh render after environment or font changes.

## Handoff

Share `output/production.zip`. It contains an allowlist of the current director sheet, storyboard PDF, prompt files, images and clean references. Older files in the working directory are excluded. Resolve paths relative to extracted `production_pack.json`. Each shot contains first/last, reference and motion. Read assets, scene, continuity and costs at the root. Source audio cues and embedded props may be private. Review them before sharing. Example provider prices are illustrative. The estimate is duration × takes × rate without vendor billing minimums. No funds are spent or recorded as actual charges.

A director HUD render remains in output. When enabled, pack obtains a separate clean render under output/clean. The film is never submitted to a generator. External takes enter via post.source. See [POST](POST.md) for streaming, timebase conversion, registration, audio and confidence limits. Pixel equality outside a mask is measured before lossy encoding. Read content warnings separately from mechanical self_check. Approval remains a human decision.

## Web contract

Use a private loopback server. The project directory, local footage and YAML must be trusted. There is no authentication. FastAPI serves an OpenAPI document at /openapi.json. Domain exceptions use RFC 9457. HTTP and request validation errors may use FastAPI detail fields.

|Route|Request and response|
|---|---|
|GET /api/project, /api/relay, /api/history|Saved text and validation, packaged demo document, previous YAML copies|
|POST /api/parse, /api/dump|yaml to project plus continuity, project to YAML|
|POST /api/frame|project, index, t in shot seconds, optional repair flag → JPEG|
|POST /api/direct|project, index, text → proposal with changes and fields|
|POST /api/import|Multipart file → generated project-relative source under imports|
|PUT /api/project|Validated yaml → saved report|
|POST /api/previs, /api/post, /api/pack|Synchronous jobs using the saved file|
|GET /api/status, /media/*, /api/download|Last disk results, output files, last built ZIP|

Review disk outputs after rebuilding. Status files may represent an earlier revision. External browser preview seeks by timestamp. VFR takes can differ at boundaries from FFmpeg's CFR conversion. Normalize takes to the project rate before critical frame selection.
