"""Render the same Last Light edit in three treatments with isolated caches."""
from pathlib import Path
import argparse
import yaml
import shutil
from previs_studio import load_project, render_previs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    project = load_project(args.project)
    if not any("stage" in s for s in project["shots"]):
        parser.error("Choose a project with stage shots")
    for cut in ("warm", "lonely", "tense"):
        for shot in project["shots"]:
            if "stage" in shot:
                shot["stage"]["cut"] = cut
        root = args.destination / ".previs-studio" / cut
        root.mkdir(parents=True, exist_ok=True)
        draft = root / "project.yaml"
        draft.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True))
        result = render_previs(draft, hud=False)
        target = args.destination / f"{cut}.mp4"
        shutil.copy2(result["mp4"], target)
        print(target, result["frame_count"], result["digest"])


if __name__ == "__main__":
    main()
