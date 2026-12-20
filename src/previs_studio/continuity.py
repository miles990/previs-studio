"""Authored continuity signals. Never imply visual approval."""
def notes(project):
    seen = {}
    previous = set()
    repaired = False
    for shot in project["shots"]:
        sid = shot["id"]
        present = set()
        for group in ("actors", "props"):
            for obj in shot.get(group, []):
                name = obj["id"]
                present.add(name)
                signature = tuple(obj.get(k) for k in ("kind", "color", "accent"))
                if name in seen and signature != seen[name][0]:
                    yield f"{sid} · {name} changes appearance"
                keys = obj.get("keyframes") or []
                direction = keys[-1]["x"] - keys[0]["x"] if keys else 0
                if name in previous and seen[name][1] * direction < 0:
                    yield f"{sid} · {name} reverses screen direction"
                seen[name] = signature, direction
        for name in sorted(previous - present):
            yield f"{sid} · {name} leaves frame"
        previous = present
        stage = shot.get("stage", {})
        if stage.get("action") == "hold" and not repaired:
            yield f"{sid} · check that repair precedes the hold"
        if stage.get("action") == "repair":
            repaired = True
        for op in project.get("post", {}).get("ops", []):
            if op.get("shot") == sid and op.get("type") == "tracked_overlay":
                yield f"{sid} · verify overlay contact and timing"
