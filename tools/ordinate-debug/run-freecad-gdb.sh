#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BIN="${ROOT_DIR}/build/release/bin/FreeCAD"
LOG_DIR="${ROOT_DIR}/tools/ordinate-debug/logs"
mkdir -p "$LOG_DIR"

if ! command -v gdb >/dev/null 2>&1; then
  echo "[error] gdb not found in PATH."
  exit 1
fi

if [[ ! -x "$BIN" ]]; then
  echo "[error] FreeCAD binary not found: $BIN"
  echo "Run: ./tools/ordinate-debug/build-techdrawgui.sh"
  exit 1
fi

ts="$(date +%Y%m%d-%H%M%S)"
log_file="${LOG_DIR}/gdb-${ts}.log"

ulimit -c unlimited || true

echo "[gdb] Log file: $log_file"
echo "[gdb] Reproduce the segfault in FreeCAD; backtrace will be dumped on exit/crash."

gdb -q \
  -ex "set pagination off" \
  -ex "set confirm off" \
  -ex "set print thread-events off" \
  -ex "handle SIGPIPE nostop noprint pass" \
  -ex "set logging file ${log_file}" \
  -ex "set logging overwrite on" \
  -ex "set logging enabled on" \
  -ex "run" \
  -ex "echo \\n===== PROGRAM STATE =====\\n" \
  -ex "info program" \
  -ex "echo \\n===== THREAD BACKTRACE =====\\n" \
  -ex "thread apply all bt full" \
  -ex "echo \\n===== END BACKTRACE =====\\n" \
  -ex "set logging enabled off" \
  -ex "quit" \
  --args "$BIN" "$@"

echo "[gdb] Finished. Output saved to: $log_file"
