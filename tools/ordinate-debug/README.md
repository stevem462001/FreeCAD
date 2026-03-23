# Ordinate Segfault Debug Workflow

Use this when `TechDraw_OrdinateAutoLayout` crashes intermittently.

## 1) Build TechDrawGui (ccache-safe)

```bash
./tools/ordinate-debug/build-techdrawgui.sh
```

## 2) Run FreeCAD under gdb and reproduce the crash

```bash
./tools/ordinate-debug/run-freecad-gdb.sh
```

What it does:
- starts `build/release/bin/FreeCAD` under `gdb`
- runs FreeCAD immediately
- when FreeCAD exits or crashes, writes full backtrace to:
  - `tools/ordinate-debug/logs/gdb-YYYYmmdd-HHMMSS.log`

## 3) If FreeCAD crashes outside gdb, collect last coredump

```bash
./tools/ordinate-debug/collect-last-core.sh
```

This writes:
- `tools/ordinate-debug/logs/core-YYYYmmdd-HHMMSS.log`

## Notes

- Preferred for crash triage: use step 2 so stack is captured in the same run.
- If `coredumpctl` is unavailable, use gdb run only.
- Keep the exact test sequence consistent (same model + same clicks) when reproducing.
