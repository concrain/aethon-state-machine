#!/usr/bin/env bash
# Thin wrapper — delegates to canonical release.sh (ADR-055).
set -euo pipefail
export RELEASE_REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
exec "$(dirname "$0")/../../../shared-scripts/release.sh" "$@"
