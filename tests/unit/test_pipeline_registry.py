"""Unit tests for PipelineRegistry."""

from __future__ import annotations

import os
import tempfile

import yaml

from aethon_state_machine.pipeline_registry import PipelineRegistry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PIPELINE_ENTRIES = [
    {
        "repo": "concrain-system/aethon/infra/pipeline/manager",
        "story_types": ["DEV"],
        "steps": ["lint", "test", "typecheck", "image-build"],
        "produces_image": True,
    },
    {
        "repo": "concrain-system/aethon/infra/pipeline/webhook-receiver",
        "story_types": ["DEV"],
        "steps": ["lint", "test", "typecheck", "image-build"],
        "produces_image": True,
    },
    {
        "repo": "concrain-system/aethon/brain",
        "story_types": ["ARCH"],
        "steps": [],
        "produces_image": False,
    },
    {
        "repo": "concrain-system/aethon/infra/api/state-machine",
        "story_types": ["DEV"],
        "steps": ["lint", "test", "typecheck"],
        "produces_image": False,
    },
    {
        "repo": "concrain-system/aethon/infra/api/ci-templates",
        "story_types": ["DEV"],
        "steps": [],
        "produces_image": False,
    },
]


def _write_pipeline_yaml(entries: list[dict]) -> str:
    fh = tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False)
    yaml.dump({"repos": entries}, fh)
    fh.close()
    return fh.name


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_load_returns_registry_with_all_repos() -> None:
    path = _write_pipeline_yaml(_PIPELINE_ENTRIES)
    try:
        registry = PipelineRegistry.load(path)
        assert registry.get_repo("concrain-system/aethon/infra/pipeline/manager") is not None
        assert registry.get_repo("concrain-system/aethon/infra/pipeline/webhook-receiver") is not None
        assert registry.get_repo("concrain-system/aethon/brain") is not None
        assert registry.get_repo("concrain-system/aethon/infra/api/state-machine") is not None
        assert registry.get_repo("concrain-system/aethon/infra/api/ci-templates") is not None
    finally:
        os.unlink(path)


def test_produces_image_true_for_manager() -> None:
    path = _write_pipeline_yaml(_PIPELINE_ENTRIES)
    try:
        registry = PipelineRegistry.load(path)
        assert registry.produces_image("concrain-system/aethon/infra/pipeline/manager") is True
    finally:
        os.unlink(path)


def test_produces_image_false_for_state_machine() -> None:
    path = _write_pipeline_yaml(_PIPELINE_ENTRIES)
    try:
        registry = PipelineRegistry.load(path)
        assert registry.produces_image("concrain-system/aethon/infra/api/state-machine") is False
    finally:
        os.unlink(path)


def test_get_repo_unknown_returns_none() -> None:
    path = _write_pipeline_yaml(_PIPELINE_ENTRIES)
    try:
        registry = PipelineRegistry.load(path)
        assert registry.get_repo("concrain-system/aethon/nonexistent") is None
    finally:
        os.unlink(path)


def test_produces_image_unknown_repo_returns_false() -> None:
    path = _write_pipeline_yaml(_PIPELINE_ENTRIES)
    try:
        registry = PipelineRegistry.load(path)
        assert registry.produces_image("concrain-system/aethon/nonexistent") is False
    finally:
        os.unlink(path)
