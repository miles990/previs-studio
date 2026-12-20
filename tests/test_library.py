import time
import io
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient
from previs_studio.library import create_library


def finish(client, response):
    token = response.json()["job"]
    for _ in range(600):
        data = client.get("/api/jobs/" + token).json()
        if data["state"] != "running":
            assert data["state"] == "done", data
            return client.get("/api/films/" + data["id"]).json()
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_first_film(tmp_path):
    client = TestClient(create_library(tmp_path))
    assert client.get("/").is_success
    assert client.get("/gallery/cat.jpg").content.startswith(b"\xff\xd8")
    client.put("/api/draft", json={"data": {"prompt": "小狐狸"}})
    data = dict(prompt="小狐狸住在月球", engine="rules", duration=5, mode="direct")
    row = finish(client, client.post("/api/create", data=data))
    assert not row["ready"]
    assert (
        client.get(row["editor"] + "api/project").json()["validation"]["shot_count"]
        == 2
    )
    row["shots"][0]["caption"] = "月亮上有一個家"
    row["shots"][0].update(duration=4, camera="pull")
    row["render"] = True
    done = finish(client, client.post("/api/films/" + row["id"], json=row))
    assert done["shots"][0]["camera"] == "pull" and done["duration"] == 6
    assert done["ready"] and client.get(done["movie"]).content[4:8] == b"ftyp"
    again = TestClient(create_library(tmp_path))
    assert again.get("/api/draft").json()["data"]["prompt"] == "小狐狸"
    assert again.get("/api/library").json()["projects"][0]["id"] == row["id"]
    new = finish(again, again.post("/api/create", data=dict(data, prompt="海洋鯨魚")))
    assert new["id"] != done["id"]
    assert again.get(done["movie"]).is_success


def test_photo_does_not_reuse_gallery(tmp_path):
    client = TestClient(create_library(tmp_path))
    src = io.BytesIO()
    Image.new("RGB", (40, 60), "red").save(src, format="PNG")
    result = finish(
        client,
        client.post(
            "/api/create",
            data=dict(
                kind="image", duration=5, engine="rules", mode="direct", subtitles=False
            ),
            files={"file": ("input.png", src.getvalue())},
        ),
    )
    image = Image.open(io.BytesIO(client.get(result["cover"]).content))
    assert np.asarray(image)[:, :, 0].mean() > 200
    assert (tmp_path / result["id"] / "photo").read_bytes() == src.getvalue()


def test_external_take_and_clean_still(tmp_path):
    from previs_studio.production import clean_frame
    from previs_studio import load_project

    client = TestClient(create_library(tmp_path))
    row = finish(
        client,
        client.post(
            "/api/create", data=dict(prompt="月球狐狸", engine="rules", duration=5)
        ),
    )
    url = "/api/films/" + row["id"]
    project = load_project(tmp_path / row["id"] / "project.yaml")
    assert client.get(url + "/still?frame=120").status_code == 422
    assert client.get(url + "/still?frame=28").content.startswith(b"\x89PNG")
    pre = client.get(row["previs"]).content
    assert (
        client.post(url + "/take", files={"file": ("bad.mp4", b"invalid")}).status_code
        == 422
    )
    path = tmp_path / row["id"] / "output"
    clip = (path / "shots/S01.mp4").read_bytes()
    assert (
        client.post(url + "/take", files={"file": ("short.mp4", clip)}).status_code
        == 422
    )
    assert client.post(url + "/take", files={"file": ("take.mp4", pre)}).is_success
    current = client.get(url).json()
    assert client.get(current["take"]).content == pre
    assert client.post(url + "/pack").is_success
    assert (path / "clean/previs.mp4").read_bytes() != pre
    assert client.get(row["previs"]).content == pre
    assert clean_frame(project, 28).size == (960, 540)
