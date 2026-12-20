"""RFC 9457 Problem Details helpers shared by CLI, MCP, and the Web UI."""

from __future__ import annotations

from typing import Any

PROBLEM_BASE = "https://github.com/miles990/previs-studio/problems"


class PrevisError(Exception):
    """Domain error that serializes as an RFC 9457 problem document."""

    def __init__(
        self,
        title: str,
        detail: str,
        *,
        status: int = 400,
        type_slug: str = "error",
        instance: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.title = title
        self.detail = detail
        self.status = status
        self.type_slug = type_slug
        self.instance = instance
        self.extra = extra or {}

    def to_problem(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": f"{PROBLEM_BASE}/{self.type_slug}",
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
        }
        if self.instance:
            payload["instance"] = self.instance
        payload.update(self.extra)
        return payload


def problem(
    title: str,
    detail: str,
    *,
    status: int = 400,
    type_slug: str = "error",
    instance: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return PrevisError(
        title,
        detail,
        status=status,
        type_slug=type_slug,
        instance=instance,
        extra=extra,
    ).to_problem()
