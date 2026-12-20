"""Time and blocking invariants of the illustrated story renderer."""

from previs_studio.story_art import render


def frame(t, **overrides):
    project = {"output": {"width": 480, "height": 270}}
    story = dict(
        hero="fox",
        color="#e46b22",
        place="moon",
        subject="earth",
        mood="lonely",
        action="discover",
    )
    story.update(overrides)
    return render(project, dict(story=story, duration=5), t)


def test_discovery_hides_then_reveals_subject():
    assert frame(0).tobytes() == frame(0, subject="flower").tobytes()
    after = frame(4)
    alternative = frame(4, subject="flower")
    assert (
        after.crop((280, 10, 430, 160)).tobytes()
        != alternative.crop((280, 10, 430, 160)).tobytes()
    )
    assert (
        after.crop((20, 70, 215, 210)).tobytes()
        == alternative.crop((20, 70, 215, 210)).tobytes()
    )
    assert frame(4).tobytes() == after.tobytes()


def test_cast_and_sets_affect_visible_frame():
    groups = dict(
        hero="fox rabbit robot cat dog bird person whale",
        place="sea moon forest snow desert city",
        mood="warm lonely tense",
        subject="earth sun star flower lantern heart",
        action="enter search discover celebrate rest",
    )
    for key, options in groups.items():
        variants = {frame(3, **{key: value}).tobytes() for value in options.split()}
        assert len(variants) == len(options.split()), key
