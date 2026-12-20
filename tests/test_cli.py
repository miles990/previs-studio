from __future__ import annotations

import json
from pathlib import Path

from previs_studio.cli import main
from tests.conftest import write_project


def test_cli_validate_json(mini_project: Path, capsys):
    code = main(["validate", str(mini_project), "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["ok"] is True
    assert payload["command"] == "validate"
    assert payload["result"]["schema_version"] == "1.0"


def test_cli_manifest_json(capsys):
    code = main(["manifest", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["result"]["schema_version"] == "1.0"
    assert "recolor_mask" in [op["type"] for op in payload["result"]["post_ops"]]
    assert "validate" in payload["result"]["commands"]


def test_cli_rfc9457_on_invalid_project(tmp_path: Path, capsys):
    bad = tmp_path / "project.yaml"
    bad.write_text("schema_version: '0.9'\nproject: {id: x}\n", encoding="utf-8")
    code = main(["validate", str(bad), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code != 0
    assert payload["status"] == 422
    assert payload["type"].endswith("/validation-error")
    assert payload["title"]
    assert payload["detail"]
    assert "errors" in payload


def test_cli_init_and_pipeline(tmp_path: Path, capsys):
    work = tmp_path / "studio"
    assert main(["init", str(work), "--json"]) == 0
    capsys.readouterr()
    project = work / "project.yaml"
    # Shrink the starter project so the CLI pipeline stays fast.
    from tests.conftest import MINI_PROJECT

    write_project(work, MINI_PROJECT)
    assert main(["previs", str(project), "--json"]) == 0
    previs = json.loads(capsys.readouterr().out)
    assert Path(previs["result"]["mp4"]).is_file()
    assert main(["pack", str(project), "--json"]) == 0
    pack = json.loads(capsys.readouterr().out)
    assert Path(pack["result"]["director_sheet"]).is_file()
    assert main(["post", str(project), "--json"]) == 0
    post = json.loads(capsys.readouterr().out)
    assert Path(post["result"]["mp4"]).is_file()
    assert post["result"]["ops"]
