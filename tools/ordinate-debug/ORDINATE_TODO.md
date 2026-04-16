# Ordinate Dimensioning TODO

## Functional Validation
- [ ] Verify `ReflowMode` behavior in live tool flow:
  - `Disabled`
  - `Last previous only`
  - `All previous`
- [ ] Verify `AllowOriginNegativeOffset` in placement reflow.
- [ ] Verify `LockFirstOffset` with and without Shift override.
- [ ] Verify `LockSameXY` when switching between X/Y ordinate placement.
- [ ] Re-check crowding with `TextClearance` extremes (`0.001 in`, `0.05 in`, `0.2 in`).
- [ ] Re-check `SnapStep` behavior for baseline drag snapping.

## Preference Rationalization
- [ ] Decide whether to keep `FixedDirectionX/Y` (currently used by auto layout only).
- [ ] Decide whether to keep `LayoutMode = Full-span distribution` as-is or revise.
- [ ] Keep `JogStubLength`, `JogStubUsePercent`, `JogStubPercent` for now.

## Geometry/Placement Rules
- [ ] Confirm all sides preserve first snapped baseline distance.
- [ ] Confirm jogged leaders keep start/end stub behavior consistent.
- [ ] Confirm no leader crosses label text in crowded layouts.
- [ ] Confirm left/right/top/bottom text edge alignment remains consistent.

## Cleanup Candidates (After Validation)
- [ ] Remove unused preference plumbing if feature is retired.
- [ ] Remove dead helper paths after final placement strategy is locked.
- [ ] Final regression pass and PR cleanup.
