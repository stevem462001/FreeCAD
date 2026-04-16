#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "[ordinate-regression] Building TechDrawGui..."
./tools/ordinate-debug/build-techdrawgui.sh

echo "[ordinate-regression] Gate 1/3: datum-biased layout invariants..."
./build/release/bin/FreeCAD -t TDTest.DrawViewOrdinateLayoutTest.DrawViewOrdinateLayoutTest.testDatumBiasedLayoutRules

echo "[ordinate-regression] Gate 2/3: crowded jogged leader geometry..."
./build/release/bin/FreeCAD -t TDTest.DrawViewOrdinateLayoutTest.DrawViewOrdinateLeaderGeometryTest.testJoggedLeadersHaveStubsAndAngledJoin

echo "[ordinate-regression] Gate 3/3: move-origin corner matrix + datum mate integrity..."
./build/release/bin/FreeCAD -t TDTest.DrawViewOrdinateLayoutTest.DrawViewOrdinateMoveOriginMatrixTest.testMoveOriginCornerMatrixPreservesPlacementAndDatumPair
./build/release/bin/FreeCAD -t TDTest.DrawViewOrdinateLayoutTest.DrawViewOrdinateMoveOriginMatrixTest.testMoveOriginCreatesMissingDatumMate

echo "[ordinate-regression] Generating fixture document..."
printf "exec(open('tools/ordinate-debug/generate-ordinate-regression-doc.py').read(), {'__file__':'tools/ordinate-debug/generate-ordinate-regression-doc.py','__name__':'__main__'})\n" \
  | ./build/release/bin/FreeCADCmd

echo "[ordinate-regression] Gate 3/5: property-level scoring (informational)..."
printf "exec(open('tools/ordinate-debug/score-ordinate-regression.py').read(), {'__file__':'tools/ordinate-debug/score-ordinate-regression.py','__name__':'__main__'})\n" \
  | ./build/release/bin/FreeCADCmd || true

echo "[ordinate-regression] Gate 4/5: export rendered SVG..."
TD_ORDINATE_SCORE_FILE="$ROOT_DIR/tools/ordinate-debug/results/OrdinatePlacementRegression.FCStd" \
TD_ORDINATE_SVG_FILE="$ROOT_DIR/tools/ordinate-debug/results/OrdinatePlacementRegression.svg" \
  "$ROOT_DIR/build/release/bin/FreeCAD" "$ROOT_DIR/tools/ordinate-debug/export-ordinate-svg.py"

echo "[ordinate-regression] Gate 5/5: rendered-output scoring (authoritative)..."
RENDER_STATUS=0
python3 "$ROOT_DIR/tools/ordinate-debug/score-ordinate-rendered.py" || RENDER_STATUS=$?

RESULT_FILE="$ROOT_DIR/tools/ordinate-debug/results/OrdinatePlacementRegression.FCStd"
if [[ "${TD_ORDINATE_OPEN:-1}" == "1" && -f "$RESULT_FILE" ]]; then
  echo "[ordinate-regression] Inline preview: minimize test windows + fit TechDraw page..."
  TD_ORDINATE_PREVIEW_FILE="$RESULT_FILE" \
  TD_ORDINATE_PREVIEW_PAUSE="${TD_ORDINATE_PREVIEW_PAUSE:-5}" \
    "$ROOT_DIR/build/release/bin/FreeCAD" "$ROOT_DIR/tools/ordinate-debug/inline-preview.py"
fi

if [[ "$RENDER_STATUS" -ne 0 ]]; then
  echo "[ordinate-regression] FAIL (rendered scoring)"
  exit "$RENDER_STATUS"
fi

echo "[ordinate-regression] PASS"
