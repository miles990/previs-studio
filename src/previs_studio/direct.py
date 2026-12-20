"""Local bilingual direction grammar. Return a proposal, never write to disk."""
import re
from copy import deepcopy
from .errors import PrevisError
from .stage import contact
from .schema import validate_document


def direct(project, index, text):
    proposed = deepcopy(project)
    shot = proposed["shots"][index]
    stage = shot.get("stage")
    if "story" not in shot and text.strip().lower().startswith("ai:"):
        from .local_direction import interpret
        text = interpret(stage, text.split(":", 1)[1].strip())
    text = text.lower()
    changes = []
    fields = []

    def set_value(obj, key, value):
        if obj.get(key) != value:
            fields.append(key)
            changes.append(f"{shot['id']} · {key} {obj.get(key, '—')} → {value}")
            obj[key] = value

    if "story" in shot:
        from .story import adjustments
        for key,value in adjustments(shot["story"],text).items():
            set_value(shot["story"],key,value)

    if stage is not None:
        for word, cut in (("孤獨|孤独|lonely", "lonely"), ("緊張|紧张|tense", "tense"),
                          ("溫暖|温暖|warm", "warm")):
            if re.search(word, text):
                set_value(stage, "cut", cut)
        if match := re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|毫米)", text):
            set_value(stage, "lens", float(match[1]))
        if match := re.search(r"(?:yaw|轉角|偏航)\s*(-?\d+)", text):
            set_value(stage, "yaw", int(match[1]))
        if stage.get("action", "repair") == "repair":
            match = re.search(r"(?:pause|hesitate|停頓|停顿|猶豫|犹豫)\s*(?:for |一下)?(半|\d+(?:\.\d+)?)?", text)
            if match:
                seconds = match[1]
                value = 0.5 if seconds == "半" else float(seconds) if seconds else stage.get("pause", 0.5) + 0.5
                set_value(stage, "pause", value)

    if match := re.search(r"(?:hold|duration|延長至|時長)\s*(\d+(?:\.\d+)?)", text):
        duration = float(match[1])
        ratio = duration / shot["duration"]
        for obj in [shot, *shot.get("actors", []), *shot.get("props", [])]:
            for key in obj.get("beats", []) + obj.get("keyframes", []):
                key["t"] *= ratio
        set_value(shot, "duration", duration)
    if not changes:
        raise PrevisError("No change", "No applicable change. Try tense, 45mm, pause 1s on repair, or hold 4s.", status=422)
    if stage is not None and stage.get("action", "repair") == "repair":
        for beat in shot.get("beats", []):
            if beat["label"].lower() == "contact":
                beat["t"] = contact(shot)
    validate_document(proposed)
    return {"project": proposed, "changes": changes, "fields": fields}
