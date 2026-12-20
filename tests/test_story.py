import pytest
from previs_studio.story import plan


def test_brief_and_model_failure(monkeypatch):
    from previs_studio.errors import PrevisError
    def unavailable(*args):
        raise PrevisError("offline","offline")
    monkeypatch.setattr("previs_studio.story.local_json",unavailable)
    film,engine,warning=plan("30秒，月球上小狐狸第一次看見地球")
    assert engine=="rules" and warning
    assert sum(s["duration"] for s in film["shots"])==30
    assert film["shots"][0]["story"]["hero"]=="fox"
    whale=plan("海上的鯨魚",10,"rules")[0]
    assert whale["shots"][0]["story"]["place"]=="sea"
    with pytest.raises(ValueError):
        plan("海上的鯨魚",10,"local")


def test_custom_design(monkeypatch):
    def model(system, payload, tokens):
        if 'brief' in payload and 'count' in payload:
            return dict(hero='custom',shots=[dict(caption="黑夜裡的水母")]*2)
        return dict(parts=[["oval",10,10,20,20,"#44AAFF"]]*4 + [["script",0,0,0,0,"#123456"]])
    monkeypatch.setattr("previs_studio.story.local_json",model)
    project=plan("紫色水母",5,"local")[0]
    assert len(project["shots"][0]["story"]["motif"])==4
