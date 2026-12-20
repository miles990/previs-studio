import os
from previs_studio.launcher import discover_model, local_socket


def test_separate_ports_are_reserved():
    with local_socket() as first, local_socket() as second:
        assert first.getsockname()[0] == "127.0.0.1"
        assert first.getsockname()[1] != second.getsockname()[1]


def test_local_model_detection(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("PREVIS_LOCAL_CLI", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    config = tmp_path / ".config/macmini-setup/llm.env"
    config.parent.mkdir(parents=True)
    cli = tmp_path / ".local/bin/llm"
    cli.parent.mkdir(parents=True)
    cli.touch(mode=0o700)
    config.write_text("LLM_BASE_URL=https://example.com")
    discover_model()
    assert "PREVIS_LOCAL_CLI" not in os.environ
    config.write_text('LLM_BASE_URL="http://127.0.0.1:8800/v1"')
    discover_model()
    assert os.environ["PREVIS_LOCAL_CLI"] == str(cli)


def test_server_binds_printed_port_and_rejects_foreign_origin():
    import subprocess
    import sys
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError

    script = """
from fastapi import FastAPI
from previs_studio.launcher import launch, local_socket
app = FastAPI()
@app.get("/")
def home():
    return "ready"
with local_socket() as sock:
    launch(app, sock, open_browser=False)
"""
    child = subprocess.Popen([sys.executable, "-c", script], text=True, stdout=subprocess.PIPE)
    try:
        from threading import Thread
        from queue import Queue
        output = Queue()
        Thread(target=lambda: output.put(child.stdout.readline()), daemon=True).start()
        url = output.get(timeout=15).strip()
        assert url.startswith("http://127.0.0.1:")
        with urlopen(url, timeout=5) as response:
            assert response.read() == b'"ready"'
        for headers in [{"Origin": "https://example.com"}, {"Host": "other.local"}]:
            try:
                urlopen(Request(url, headers=headers), timeout=5)
            except HTTPError as error:
                assert error.code == 403
            else:
                raise AssertionError("foreign browser context accepted")
    finally:
        child.terminate()
        child.wait(timeout=10)
