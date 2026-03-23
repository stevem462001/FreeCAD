#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "[build] Building TechDrawGui with ccache disabled..."
CCACHE_DISABLE=1 cmake --build build/release --target TechDrawGui --parallel
echo "[build] Done."
