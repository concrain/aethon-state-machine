"""Pipeline registry: YAML-based lookup for repo pipeline steps."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class PipelineRegistry:
    """In-memory registry loaded from pipeline.yml.

    Schema per entry:
        repo: str
        story_types: list[str]
        steps: list[str]
    """

    def __init__(self, entries: dict[str, dict[str, Any]]) -> None:
        self._entries = entries

    @classmethod
    def load(cls, path: str | Path) -> PipelineRegistry:
        """Read pipeline.yml and return a populated registry."""
        with open(path) as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
        entries: dict[str, dict[str, Any]] = {}
        for item in raw.get("repos", []):
            entries[item["repo"]] = {
                "story_types": list(item.get("story_types", [])),
                "steps": list(item.get("steps", [])),
            }
        return cls(entries)

    def get_repo(self, repo: str) -> dict[str, Any] | None:
        """Return the entry for repo, or None if not found."""
        return self._entries.get(repo)

    def produces_image(self, repo: str) -> bool:
        """Return True if the repo's steps include 'image-build' (§12)."""
        entry = self._entries.get(repo)
        if entry is None:
            return False
        return "image-build" in entry["steps"]
