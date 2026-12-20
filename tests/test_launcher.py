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
