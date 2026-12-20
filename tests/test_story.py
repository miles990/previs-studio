import pytest
from previs_studio.story import plan


def test_brief_and_model_failure(monkeypatch):
    from previs_studio.errors import PrevisError

    def unavailable(*args):
        raise PrevisError("offline", "offline")

    monkeypatch.setattr("previs_studio.story.local_json", unavailable)
    film, engine, warning = plan("30秒，月球上小狐狸第一次看見地球")
    assert engine == "rules" and warning
    assert sum(s["duration"] for s in film["shots"]) == 30
    assert film["shots"][0]["story"]["hero"] == "fox"
    whale = plan("海上的鯨魚", 10, "rules")[0]
    assert whale["shots"][0]["story"]["place"] == "sea"
    with pytest.raises(ValueError):
        plan("海上的鯨魚", 10, "local")


def test_custom_design(monkeypatch):
    def model(system, payload, tokens):
        if "brief" in payload and "count" in payload:
            return dict(hero="custom", shots=[dict(caption="黑夜裡的水母")] * 2)
        return dict(
            parts=[["oval", 10, 10, 20, 20, "#44AAFF"]] * 4
            + [["script", 0, 0, 0, 0, "#123456"]]
        )

    monkeypatch.setattr("previs_studio.story.local_json", model)
    project = plan("紫色水母", 5, "local")[0]
    assert len(project["shots"][0]["story"]["motif"]) == 4


def test_story_movie_and_subtitles(tmp_path):
    from previs_studio.previs import render_previs
    from previs_studio.story_media import compose
    import yaml

    project = plan("月球上的狐狸", 5, "rules")[0]
    project["output"].update(width=320, height=180, fps=4)
    shot = project["shots"][0]
    before = compose(project, shot, 1)
    shot["story"]["subtitles"] = False
    assert before.tobytes() != compose(project, shot, 1).tobytes()
    path = tmp_path / "project.yaml"
    path.write_text(yaml.safe_dump(project))
    assert render_previs(path)["frame_count"] == 20


def test_direct_story_changes_only_one_shot():
    from previs_studio.direct import direct

    project = plan("海上鯨魚", 10, "rules")[0]
    result = direct(project, 0, "拉近一點，溫暖")
    assert (
        result["project"]["shots"][0]["story"]["zoom"]
        > project["shots"][0]["story"]["zoom"]
    )
    assert result["project"]["shots"][1] == project["shots"][1]


def test_cli_and_mcp_share_story(tmp_path):
    from previs_studio.mcp_server import _call_tool
    from previs_studio.cli import main
    from previs_studio.project import load_project

    prompt = "10秒 海上的鯨魚"
    assert (
        main(["init", str(tmp_path / "cli"), "--story", prompt, "--engine", "rules"])
        == 0
    )
    result = _call_tool(
        "init_project",
        dict(directory=str(tmp_path / "mcp"), story=prompt, engine="rules"),
    )
    assert result["structuredContent"]["engine"] == "rules"
    assert load_project(tmp_path / "mcp/project.yaml") == load_project(
        tmp_path / "cli/project.yaml"
    )


def test_directed_pacing_and_continuity(monkeypatch):
    shots = [
        dict(action=a, camera=c, seconds=d, caption="聽見了")
        for a, c, d in [
            ("search", "push", 3),
            ("discover", "locked", 6),
            ("celebrate", "pull", 3),
        ]
    ]
    monkeypatch.setattr(
        "previs_studio.story.local_json", lambda *args: dict(hero="fox", shots=shots)
    )
    film = plan("小狐狸", 12, "local")[0]["shots"]
    assert [s["duration"] for s in film] == [3, 6, 3]
    assert (
        film[0]["story"]["action"] == "search"
        and film[1]["story"]["camera"] == "locked"
    )
    shots[-1].update(seconds=200, action="search")
    film = plan("小狐狸", 12, "local")[0]["shots"]
    assert [s["duration"] for s in film] == [4, 4, 4]
    assert film[-1]["story"]["action"] == "rest"
