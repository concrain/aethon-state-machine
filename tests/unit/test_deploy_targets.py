"""Unit tests for deploy_targets: compute_image_required, DeployTargetsRegistry, Projector Merged handling."""

import tempfile
import os
from unittest.mock import MagicMock

import yaml

from aethon_state_machine.deploy_targets import (
    DeployTargetsRegistry,
    compute_image_required,
    load_default_registry,
)
from aethon_state_machine.projector import Projector


# ---------------------------------------------------------------------------
# compute_image_required — AC-2 / AC-3
# ---------------------------------------------------------------------------


def test_compute_image_required_dockerfile_match() -> None:
    diff = "+++ b/Dockerfile\n- FROM python:3.13\n+ FROM python:3.13-slim"
    assert compute_image_required(diff) is True


def test_compute_image_required_ci_yml_match() -> None:
    diff = "+++ b/.gitlab-ci.yml\n+ docker-build-job:"
    assert compute_image_required(diff) is True


def test_compute_image_required_no_match() -> None:
    diff = "+++ b/src/aethon_state_machine/projector.py\n+ # comment"
    assert compute_image_required(diff) is False


def test_compute_image_required_empty_diff() -> None:
    assert compute_image_required("") is False


# ---------------------------------------------------------------------------
# DeployTargetsRegistry — AC-4 / AC-7 / AC-8
# ---------------------------------------------------------------------------


def _write_yaml(entries: list[dict]) -> str:
    """Write entries to a temp YAML file and return the path."""
    fh = tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", delete=False
    )
    yaml.dump(entries, fh)
    fh.close()
    return fh.name


def test_deploy_targets_registry_lookup_found() -> None:
    path = _write_yaml([
        {"service": "worker-consumer", "ip": "192.168.1.100", "deploy_required": True},
    ])
    try:
        registry = DeployTargetsRegistry.from_yaml(path)
        result = registry.lookup("worker-consumer")
        assert result == {"ip": "192.168.1.100", "deploy_required": True}
    finally:
        os.unlink(path)


def test_deploy_targets_registry_lookup_not_found() -> None:
    path = _write_yaml([
        {"service": "worker-consumer", "ip": "192.168.1.100", "deploy_required": True},
    ])
    try:
        registry = DeployTargetsRegistry.from_yaml(path)
        assert registry.lookup("nonexistent-service") is None
    finally:
        os.unlink(path)


def test_deploy_targets_registry_from_yaml() -> None:
    entries = [
        {"service": "worker-consumer", "ip": "192.168.1.100", "deploy_required": True},
        {"service": "manager-subscribe", "ip": "192.168.1.101", "deploy_required": False},
    ]
    path = _write_yaml(entries)
    try:
        registry = DeployTargetsRegistry.from_yaml(path)
        assert registry.lookup("worker-consumer") == {"ip": "192.168.1.100", "deploy_required": True}
        assert registry.lookup("manager-subscribe") == {"ip": "192.168.1.101", "deploy_required": False}
        assert registry.lookup("other") is None
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# load_default_registry — AC-4
# ---------------------------------------------------------------------------


def test_load_default_registry_missing_env_var(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("DEPLOY_TARGETS_PATH", raising=False)
    assert load_default_registry() is None


def test_load_default_registry_absent_file(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("DEPLOY_TARGETS_PATH", "/nonexistent/path/targets.yaml")
    assert load_default_registry() is None


# ---------------------------------------------------------------------------
# Projector Merged event — AC-6 / AC-9
# ---------------------------------------------------------------------------


def _make_projector_with_registry(
    hget_data: dict[str, str | bytes | None],
    registry: DeployTargetsRegistry | None = None,
) -> tuple[Projector, MagicMock]:
    redis = MagicMock()

    def _hget(key: str, field: str) -> str | bytes | None:
        return hget_data.get(field)

    redis.hget.side_effect = _hget
    store = MagicMock()
    return Projector(redis_client=redis, event_store=store, registry=registry), redis


def test_projector_merged_event_sets_image_required_true() -> None:
    diff = "diff --git a/Dockerfile b/Dockerfile"
    projector, redis = _make_projector_with_registry({
        "state": None,
        "image_required": "false",
        "mr_diff": diff,
        "gitlab_project_path": "aethon/services/worker-consumer",
    })
    projector.apply("DEV-170", {"state": "merged"})
    calls = [str(c) for c in redis.hset.call_args_list]
    # At least one hset call must include image_required=true
    merged_call = redis.hset.call_args_list[-1]
    mapping = merged_call.kwargs.get("mapping") or merged_call.args[1] if len(merged_call.args) > 1 else merged_call.kwargs["mapping"]
    assert mapping.get("image_required") == "true"


def test_projector_merged_event_sets_image_required_false() -> None:
    projector, redis = _make_projector_with_registry({
        "state": None,
        "image_required": "false",
        "mr_diff": "",
        "gitlab_project_path": "aethon/services/worker-consumer",
    })
    projector.apply("DEV-170", {"state": "merged"})
    merged_call = redis.hset.call_args_list[-1]
    mapping = merged_call.kwargs.get("mapping") or merged_call.args[1] if len(merged_call.args) > 1 else merged_call.kwargs["mapping"]
    assert mapping.get("image_required") == "false"


def test_projector_merged_event_sets_deploy_fields() -> None:
    registry = DeployTargetsRegistry(entries={
        "worker-consumer": {"ip": "192.168.1.100", "deploy_required": True},
    })
    projector, redis = _make_projector_with_registry(
        {
            "state": None,
            "image_required": "false",
            "mr_diff": "",
            "gitlab_project_path": "aethon/services/worker-consumer",
        },
        registry=registry,
    )
    projector.apply("DEV-170", {"state": "merged"})
    merged_call = redis.hset.call_args_list[-1]
    mapping = merged_call.kwargs.get("mapping") or merged_call.args[1] if len(merged_call.args) > 1 else merged_call.kwargs["mapping"]
    assert mapping.get("deploy_required") == "true"
    assert mapping.get("deploy_target_ip") == "192.168.1.100"


def test_projector_merged_event_does_not_overwrite_image_required_when_already_true() -> None:
    registry = DeployTargetsRegistry(entries={})
    projector, redis = _make_projector_with_registry(
        {
            "state": None,
            "image_required": "true",  # already set externally
            "mr_diff": "",
        },
        registry=registry,
    )
    projector.apply("DEV-170", {"state": "merged"})
    # merged fields will only have deploy fields (registry empty → empty dict → no second hset)
    # The point is image_required must NOT appear in the merged mapping
    if redis.hset.call_count > 0:
        merged_call = redis.hset.call_args_list[-1]
        mapping = (
            merged_call.kwargs.get("mapping")
            or (merged_call.args[1] if len(merged_call.args) > 1 else {})
        )
        assert "image_required" not in mapping
