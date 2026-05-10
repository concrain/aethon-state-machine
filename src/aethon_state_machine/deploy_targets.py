"""Deploy-targets registry: YAML-based lookup for image and deploy routing at Merged entry."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import yaml

# Paths that, when touched in an MR diff, indicate an image build is required.
IMAGE_BUILD_PATHS: tuple[str, ...] = ("Dockerfile", "docker-compose", ".gitlab-ci.yml")

_ENV_VAR = "DEPLOY_TARGETS_PATH"


# ---------------------------------------------------------------------------
# Pure routing function
# ---------------------------------------------------------------------------


def compute_image_required(mr_diff: str) -> bool:
    """Return True if mr_diff contains any image-build path pattern.

    Pure function — no I/O.
    """
    if not mr_diff:
        return False
    return any(pattern in mr_diff for pattern in IMAGE_BUILD_PATHS)


# ---------------------------------------------------------------------------
# Deploy-targets registry
# ---------------------------------------------------------------------------


@dataclass
class DeployTargetsRegistry:
    """In-memory registry loaded from a YAML file.

    Schema per entry: {service: str, ip: str, deploy_required: bool}
    """

    entries: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_yaml(cls, path: str) -> DeployTargetsRegistry:
        """Read targets.yaml and return a populated registry."""
        with open(path) as fh:
            raw: list[dict[str, Any]] = yaml.safe_load(fh) or []
        parsed: dict[str, dict[str, Any]] = {}
        for item in raw:
            parsed[item["service"]] = {
                "ip": str(item.get("ip", "")),
                "deploy_required": bool(item.get("deploy_required", False)),
            }
        return cls(entries=parsed)

    def lookup(self, service_name: str) -> dict[str, Any] | None:
        """Return {ip, deploy_required} for service_name, or None if not found."""
        return self.entries.get(service_name)


def load_default_registry() -> DeployTargetsRegistry | None:
    """Load registry from the path in DEPLOY_TARGETS_PATH env var.

    Returns None if the env var is unset or the file is absent.
    """
    path = os.environ.get(_ENV_VAR)
    if not path:
        return None
    try:
        return DeployTargetsRegistry.from_yaml(path)
    except (FileNotFoundError, OSError):
        return None


# ---------------------------------------------------------------------------
# Projector helper — called at Merged entry
# ---------------------------------------------------------------------------


def _decode(value: bytes | str | None) -> str:
    """Decode a Redis bytes value to str; return empty string for None."""
    if value is None:
        return ""
    return value.decode() if isinstance(value, bytes) else str(value)


def _compute_deploy_fields(
    redis: Any, hash_key: str, registry: DeployTargetsRegistry
) -> dict[str, str]:
    """Return deploy_required + deploy_target_ip from registry lookup."""
    project_path = _decode(redis.hget(hash_key, "gitlab_project_path"))
    service_name = project_path.split("/")[-1] if project_path else ""
    entry = registry.lookup(service_name) if service_name else None
    if entry is None:
        return {}
    return {
        "deploy_required": "true" if entry["deploy_required"] else "false",
        "deploy_target_ip": entry["ip"],
    }


def compute_merged_fields(
    redis: Any,
    hash_key: str,
    registry: DeployTargetsRegistry | None,
) -> dict[str, str]:
    """Return hash fields to write at Merged entry.

    - Sets image_required from mr_diff unless already "true" in the hash.
    - Sets deploy_required + deploy_target_ip from registry lookup by service name
      (derived from the last segment of gitlab_project_path).
    - Returns an empty dict when there is nothing to write.
    """
    result: dict[str, str] = {}
    current_ir = _decode(redis.hget(hash_key, "image_required"))
    if current_ir != "true":
        mr_diff = _decode(redis.hget(hash_key, "mr_diff"))
        result["image_required"] = "true" if compute_image_required(mr_diff) else "false"
    if registry is not None:
        result.update(_compute_deploy_fields(redis, hash_key, registry))
    return result
