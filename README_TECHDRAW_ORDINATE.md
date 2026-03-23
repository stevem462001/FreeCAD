# TechDraw Ordinate Dimensions

This document summarizes the native C++ changes added for an initial ordinate-dimension workflow in TechDraw.

## What Was Added

### New App object

- `TechDraw::DrawViewOrdinateDimension`
- Files:
  - `src/Mod/TechDraw/App/DrawViewOrdinateDimension.h`
  - `src/Mod/TechDraw/App/DrawViewOrdinateDimension.cpp`

### Object behavior

- Stores origin and target references:
  - `OriginReference` (`App::PropertyLinkSub`)
  - `TargetReference` (`App::PropertyLinkSub`)
- Stores ordinate settings:
  - `Axis` (`X` or `Y`)
  - `BaselineOffset`
  - `StackSpacing`
  - `StackIndex`
- Converts origin/target into `References2D` and then reuses the existing `DrawViewDimension` execution path.
- Auto-sets `Type` to:
  - `DistanceX` for X ordinate
  - `DistanceY` for Y ordinate
- Places label position based on baseline offset + stacking index.

## GUI Commands Added

- `TechDraw_OrdinateDimension` (interactive, single-tool workflow)
- `TechDraw_HorizontalOrdinateDimension`
- `TechDraw_VerticalOrdinateDimension`

Implemented in:

- `src/Mod/TechDraw/Gui/CommandCreateDims.cpp`
- Registered in command manager and inserted into:
  - Dimension command group
  - TechDraw dimensions menu/toolbar

Workbench wiring in:

- `src/Mod/TechDraw/Gui/Workbench.cpp`

## Current Usage

### Interactive (Fusion-like) flow

1. Start `Ordinate Dimension`.
2. Click one vertex for the zero/origin.
3. Drag/place immediately to create the initial `0` ordinate leader from that origin.
4. Click a target vertex.
5. Drag:
   - drag direction infers X vs Y ordinate mode,
   - baseline offset is magnet-snapped in nominal increments.
6. Left-click to place.
7. Tool stays active for next target pick/place.
8. `Esc` or right-click exits.

Behavior notes:

- First origin placement now creates a placeable zero ordinate leader.
- Baselines are reused per axis (new dimensions snap to the previously set X0/Y0 offsets).
- Ordinate text orientation:
  - X-ordinate leaders keep horizontal text.
  - Y-ordinate leaders rotate text vertically.
- Initial endpoint glyphs are rendered:
  - origin-reference endpoint: concentric datum circles,
  - vertex endpoint: square marker.
  - glyphs are preview-only and hidden once the dimension is placed.

### New Preferences (TechDraw -> Dimensions -> Ordinate Dimensions)

- `Offset snap increment`: drag snap spacing for baseline placement.
- `Leader start gap`: gap between picked feature and start of leader.
- `Text offset from leader`: initial offset of text from the leader breakpoint.
- `Text clearance buffer`: minimum spacing between text anchors on the same baseline.

### Batch flow (existing explicit axis commands)

1. Open TechDraw page with a view.
2. Select at least 2 vertices in the same view.
3. Run:
   - `Horizontal Ordinate Dimension` for X-values, or
   - `Vertical Ordinate Dimension` for Y-values.
4. First selected vertex is treated as origin.
5. One ordinate dimension object is created per additional selected vertex.

## Current Scope and Limits

- Interactive picking is still vertex-first; center/edge/quadrant semantic picks are pending.
- No custom task panel yet.
- No explicit “origin marker” object yet.
- Magnet snap step is currently fixed in code (`2.0` mm nominal).

## Next Recommended Technical Steps

1. Add task panel for:
   - axis direction (left/right, up/down)
   - baseline offset
   - stack spacing
2. Add center/edge reference support.
3. Add smarter overlap avoidance and angled leader rules.
4. Add tests under `src/Mod/TechDraw/TDTest`.
