# Install and deploy

For the personal Mac app see [build and launch](MAC.md). Use `previs-home` after Python installation for an automatically assigned port. The fixed-port examples below are separate single-project deployments. Check port availability first.

`previs-studio` runs on the creator's machine. Python 3.11+ and `ffmpeg`/`ffprobe` on `PATH` are required.

## Prerequisites

| Component | Why |
| --- | --- |
| Python 3.11+ | Package runtime |
| ffmpeg + ffprobe | H.264 mux and media probe |
| A TrueType font | HUD and `patch_text` (DejaVu, Liberation, Arial, or Segoe) |

Verify:

```bash
python3 --version
ffmpeg -version
ffprobe -version
```

## Install the package

From a clone:

```bash
git clone https://github.com/miles990/previs-studio.git
cd previs-studio
```

### pip

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

### uv

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### pipx (CLI only)

```bash
pipx install .
# after a PyPI release: pipx install previs-studio
```

Editable installs keep `SKILL.md` and `examples/` next to the code.

## macOS

### Apple Silicon or Intel

```bash
brew install python ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
previs-studio manifest
```

If `previs-studio` is not found, ensure the venv is active or `~/.local/bin` is on `PATH`.

## Linux

Debian/Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg fonts-dejavu-core
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Fedora:

```bash
sudo dnf install -y python3 ffmpeg
```

Headless servers should use the declared dependency `opencv-python-headless` (already the default).

## Windows

### WSL2 (recommended)

Use the Linux steps inside Ubuntu on WSL2. Serve with `--host 0.0.0.0` if you open the UI from the Windows browser.

### Native Windows

1. Install Python 3.11+ from python.org (enable "Add to PATH").
2. Install ffmpeg (winget, chocolatey, or a static build) and confirm `ffmpeg -version` in PowerShell.
3. Then:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
previs-studio manifest
```

## Docker

```bash
docker build -t previs-studio:0.3.0 .
docker compose up --build
```

Compose mounts `examples/satellite-robot` at `/work` and serves the UI on port 8765.

One-off CLI inside the image:

```bash
docker run --rm -v "$PWD/examples/satellite-robot:/work" -w /work previs-studio:0.3.0 \
  previs /work/project.yaml --json
```

The image includes ffmpeg and DejaVu fonts.

## Local Web UI

```bash
previs-studio serve --project examples/satellite-robot/project.yaml
# http://127.0.0.1:8765
```

Defaults bind to localhost only.

## LAN serving

```bash
previs-studio serve --host 0.0.0.0 --port 8765 --project ./project.yaml
```

Open `http://<lan-ip>:8765` from another device. There is **no authentication** in standalone serve. Use LAN bind only on trusted networks.

## Private Tailscale HTTPS

1. Install Tailscale on the studio machine and the viewing device.
2. Serve locally: `previs-studio serve --host 127.0.0.1 --port 8765`
3. Publish HTTPS on the tailnet:

```bash
tailscale serve --bg 8765
# or older clients:
tailscale serve https / http://127.0.0.1:8765
```

Teammates open the machine's `*.ts.net` URL. Traffic stays on the tailnet; previs-studio itself still speaks plain HTTP on localhost.

To stop: `tailscale serve reset`.

## Reverse proxy notes

If you put nginx or Caddy in front:

- Proxy `/` and `/api/` and `/media/` and `/static/` to `127.0.0.1:8765`
- Disable response buffering for video if playback stutters
- Add your own auth (basic auth, SSO, Tailscale) — the app does not ship login
- Set `client_max_body_size` high enough for YAML saves (allow for local video imports and embedded PCM/GLB data)

Example Caddy:

```
studio.example.internal {
  reverse_proxy 127.0.0.1:8765
}
```

## MCP server

```bash
previs-studio-mcp
```

The process speaks newline-delimited JSON-RPC on stdin/stdout. Do not wrap it in a TTY logger that writes to stdout.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `ffmpeg not found` | Install ffmpeg and reopen the shell so `PATH` updates |
| `ffprobe not found` | Same package as ffmpeg on most distros |
| OpenCV import error on slim Linux | `apt-get install -y libgl1 libglib2.0-0` or use the Docker image |
| Black or empty MP4 | Confirm the project validates; check `output/previs_report.json` |
| HUD text missing | Install `fonts-dejavu-core` or another TrueType font listed in `previs.py` |
| `spill_warning: true` | Narrow HSV bounds or ROI; raise `max_area_ratio` only if the larger change is intentional |
| Port 8765 in use | `previs-studio serve --port 8770` |
| Web UI loads but media 404 | Run previs/post first so `output/` exists next to `project.yaml` |
| MCP client hangs | Confirm the client launches `previs-studio-mcp` with stdio, not HTTP |
| Windows path issues | Prefer WSL2; otherwise use absolute paths in `--project` |

## Uninstall

```bash
pip uninstall previs-studio
# or
pipx uninstall previs-studio
```

## Verify a wheel from outside the checkout

```sh
python -m pip wheel --no-deps . -w dist
python -m venv /tmp/previs-check
/tmp/previs-check/bin/python -m pip install dist/previs_studio-0.2.0-py3-none-any.whl
cd /tmp
/tmp/previs-check/bin/previs-studio init my-relay --relay
/tmp/previs-check/bin/previs-studio serve --project my-relay/project.yaml
```

Use a fresh directory. FFmpeg must provide libx264 and AAC. Optional Tesseract with English data enables first-frame text checks. The loopback server writes to imports, output and .previs-studio beside the project. Back up the project and imports together. Exclude these private directories from container build contexts and public repositories.
