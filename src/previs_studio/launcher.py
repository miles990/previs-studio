"""Launch a private film library on a kernel-assigned loopback socket."""

import argparse
import os
from pathlib import Path
import socket
import threading
import time
import webbrowser

import uvicorn


def discover_model():
    """Use the known local CLI only when the user has configured it."""
    cli = Path.home() / ".local/bin/llm"
    config = (
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "macmini-setup/llm.env"
    )
    if cli.is_file() and os.access(cli, os.X_OK) and config.is_file():
        import re

        if re.search(
            r"""(?m)^(?:export )?LLM_BASE_URL=['"]?http://127\.0\.0\.1:8800/v1/?['"]?\s*$""",
            config.read_text(),
        ):
            os.environ.setdefault("PREVIS_LOCAL_CLI", str(cli))


def local_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    return sock


def launch(app, sock, desktop=False, open_browser=True):
    from starlette.responses import PlainTextResponse

    host = f"127.0.0.1:{sock.getsockname()[1]}"
    origin = f"http://{host}"

    @app.middleware("http")
    async def local_only(request, call_next):
        if (
            request.headers.get("host") != host
            or request.headers.get("origin", origin) != origin
        ):
            return PlainTextResponse("僅接受工作室本機頁面", status_code=403)
        return await call_next(request)

    server = uvicorn.Server(
        uvicorn.Config(app, proxy_headers=False, log_level="warning")
    )
    parent = os.getppid()

    def announce():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        print(origin + "/", flush=True)
        if open_browser:
            webbrowser.open(origin + "/")
        while desktop and not server.should_exit:
            if os.getppid() != parent:
                server.should_exit = True
            time.sleep(1)

    threading.Thread(target=announce, daemon=True).start()
    server.run(sockets=[sock])


def main():
    from .library import create_library

    parser = argparse.ArgumentParser(description="Previs Studio 桌面工作室")
    parser.add_argument(
        "--root", type=Path, default=Path.home() / "Movies/Previs Studio"
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    discover_model()
    with local_socket() as sock:
        launch(
            create_library(args.root.resolve()), sock, args.desktop, not args.no_browser
        )


if __name__ == "__main__":
    main()
