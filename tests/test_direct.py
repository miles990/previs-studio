from fastapi.testclient import TestClient
from previs_studio.serve import create_app


def test_propose(tmp_path):
    client = TestClient(create_app(tmp_path / "project.yaml"))
    project = client.get("/api/relay").json()
    body = dict(project=project, index=2, t=3.3)
    before = client.post("/api/frame", json=body)
    assert before.content.startswith(b"\xff\xd8")
    proposal = client.post("/api/direct", json=dict(body, text="孤獨，猶豫1秒")).json()
    shots = proposal["project"]["shots"]
    assert shots[2]["stage"]["pause"] == 1
    assert shots[:2]+shots[3:] == project["shots"][:2]+project["shots"][3:]
    assert before.content != client.post("/api/frame", json=dict(body, project=proposal["project"])).content
    assert client.post("/api/direct", json=dict(body, text="xxyy")).status_code == 422
    assert not (tmp_path / "project.yaml").exists()
