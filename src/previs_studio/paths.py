"""Safe identifiers and output-path containment."""

from __future__ import annotations

import re
from pathlib import Path

from previs_studio.errors import PrevisError

SAFE_SHOT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def require_safe_shot_id(shot_id: object) -> str:
    if not isinstance(shot_id, str) or ".." in shot_id or not SAFE_SHOT_ID.fullmatch(shot_id):
        raise PrevisError(
            "Unsafe shot id",
            "Shot IDs must be filename-safe identifiers: "
            "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ with no '..', slashes, or absolute paths.",
            status=422,
            type_slug="unsafe-shot-id",
            extra={"shot_id": shot_id},
        )
    return shot_id


def contained_path(root: str | Path, *parts: str | Path) -> Path:
    root_resolved = Path(root).resolve()
    candidate = root_resolved.joinpath(*[str(part) for part in parts]).resolve()
    if candidate != root_resolved and not candidate.is_relative_to(root_resolved):
        raise PrevisError(
            "Output path escaped the project output directory",
            f"{candidate} is outside {root_resolved}",
            status=400,
            type_slug="path-escape",
            extra={"path": str(candidate), "root": str(root_resolved)},
        )
    return candidate
