#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOG_DIR="${ROOT_DIR}/tools/ordinate-debug/logs"
mkdir -p "$LOG_DIR"

if ! command -v coredumpctl >/dev/null 2>&1; then
  echo "[error] coredumpctl not found."
  exit 1
fi

if ! command -v gdb >/dev/null 2>&1; then
  echo "[error] gdb not found."
  exit 1
fi

ts="$(date +%Y%m%d-%H%M%S)"
log_file="${LOG_DIR}/core-${ts}.log"

echo "[core] Collecting latest FreeCAD core via coredumpctl..."
if ! coredumpctl info FreeCAD >/dev/null 2>&1; then
  echo "[core] No FreeCAD coredump found."
  exit 1
fi

coredumpctl gdb FreeCAD --batch \
  -ex "set pagination off" \
  -ex "echo \\n===== COREDUMP PROGRAM STATE =====\\n" \
  -ex "info program" \
  -ex "echo \\n===== COREDUMP THREAD BACKTRACE =====\\n" \
  -ex "thread apply all bt full" \
  -ex "echo \\n===== END BACKTRACE =====\\n" \
  >"$log_file" 2>&1

echo "[core] Backtrace saved to: $log_file"
