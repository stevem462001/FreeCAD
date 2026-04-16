#!/usr/bin/env python3
"""
Score ordinate regression output from a saved FCStd fixture.

This script is intended to be executed under FreeCADCmd.
"""

import os
import sys
import json

import FreeCAD

INCH = 25.4
PART_WIDTH = 5.0 * INCH
PART_HEIGHT = 3.0 * INCH
PERIMETER_OFFSET = 1.0 * INCH

LEFT_COLUMN_X = 0.90 * INCH
LEFT_COLUMN_YS = [
    0.40 * INCH,
    0.55 * INCH,
    0.70 * INCH,
]
ROW_XS = [
    2.10 * INCH,
    2.30 * INCH,
    2.50 * INCH,
    2.70 * INCH,
]
BOTTOM_ROW_Y = 0.45 * INCH
TOP_ROW_Y = BOTTOM_ROW_Y + (2.0 * INCH)


def _unpack_link_sub(value):
    if isinstance(value, list):
        if not value:
            return None, ""
        value = value[0]
    if not isinstance(value, tuple) or len(value) < 2:
        return None, ""
    obj = value[0]
    subs = value[1]
    if isinstance(subs, (tuple, list)):
        sub = subs[0] if subs else ""
    else:
        sub = subs
    return obj, str(sub)


def _as_float(value):
    if hasattr(value, "Value"):
        return float(value.Value)
    return float(value)


def _axis_index(dim):
    axis = dim.Axis
    if isinstance(axis, int):
        return axis
    return 1 if str(axis).upper() == "Y" else 0


def _resolve_vertex_point(view, sub_name):
    vertex = view.getVertexBySelection(sub_name)
    if not vertex:
        return None
    return FreeCAD.Vector(vertex.Point.x, vertex.Point.y, vertex.Point.z)


def _collect_view_bounds(view):
    pts = []
    for i in range(0, 1200):
        try:
            v = view.getVertexByIndex(i)
        except Exception:
            continue
        if not v:
            continue
        pts.append((v.Point.x, v.Point.y))
    if not pts:
        raise RuntimeError("No projected vertices found")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return {
        "min_x": min(xs),
        "max_x": max(xs),
        "min_y": min(ys),
        "max_y": max(ys),
    }


def _expected_targets(bounds):
    def model_to_view(x_model, y_model):
        return (bounds["min_x"] + x_model, bounds["min_y"] + y_model)

    datum = model_to_view(0.0, 0.0)
    return {
        (1, -1): [datum] + [model_to_view(LEFT_COLUMN_X, y) for y in LEFT_COLUMN_YS],
        (0, 1): [model_to_view(x, TOP_ROW_Y) for x in ROW_XS],
        (0, -1): [datum] + [model_to_view(x, BOTTOM_ROW_Y) for x in ROW_XS],
    }


def _distance_xy(a, b):
    dx = float(a[0]) - float(b[0])
    dy = float(a[1]) - float(b[1])
    return (dx * dx + dy * dy) ** 0.5


def _match_expected_targets(expected_points, actual_points, tol):
    candidates = []
    for ai, actual in enumerate(actual_points):
        for ei, expected in enumerate(expected_points):
            candidates.append((_distance_xy(actual, expected), ai, ei))
    candidates.sort(key=lambda item: item[0])

    matched_actual = set()
    matched_expected = set()
    matches = []
    for dist, ai, ei in candidates:
        if dist > tol:
            continue
        if ai in matched_actual or ei in matched_expected:
            continue
        matched_actual.add(ai)
        matched_expected.add(ei)
        matches.append((ai, ei, dist))

    missing_expected = [idx for idx in range(len(expected_points)) if idx not in matched_expected]
    extra_actual = [idx for idx in range(len(actual_points)) if idx not in matched_actual]
    return matches, missing_expected, extra_actual


def _score_dim(dim, view, bounds):
    axis = _axis_index(dim)
    origin_obj, origin_sub = _unpack_link_sub(dim.OriginReference)
    target_obj, target_sub = _unpack_link_sub(dim.TargetReference)
    if origin_obj != view or target_obj != view:
        return None
    if not origin_sub or not target_sub:
        return None

    origin = _resolve_vertex_point(view, origin_sub)
    target = _resolve_vertex_point(view, target_sub)
    if origin is None or target is None:
        return None

    scale = _as_float(getattr(view, "Scale", 1.0))
    if abs(scale) <= 1.0e-9:
        scale = 1.0

    center_x = (bounds["min_x"] + bounds["max_x"]) * 0.5
    center_y = (bounds["min_y"] + bounds["max_y"]) * 0.5
    text_x = _as_float(dim.X) / scale
    text_y = _as_float(dim.Y) / scale
    if axis == 1:
        baseline = origin.x + _as_float(dim.BaselineOffset)
        side = 1 if baseline >= center_x else -1
        edge = bounds["max_x"] if side > 0 else bounds["min_x"]
        text_along = text_x
        text_across = text_y
        target_across = target.y
    else:
        # Canonical X-ordinate mapping:
        # baseline_y = origin_y - BaselineOffset
        baseline = origin.y - _as_float(dim.BaselineOffset)
        side = 1 if baseline >= center_y else -1
        edge = bounds["max_y"] if side > 0 else bounds["min_y"]
        text_along = text_y
        text_across = text_x
        target_across = target.x

    perimeter_dist = abs(baseline - edge)
    along_dist = abs(text_along - baseline)
    across_dev = abs(text_across - target_across)

    min_text_clear = 3.0
    max_across_dev = 40.0

    perimeter_ok = abs(perimeter_dist - PERIMETER_OFFSET) <= 0.5
    direction_ok = (text_along - baseline) * side >= min_text_clear
    across_ok = across_dev <= max_across_dev
    is_datum = _distance_xy((origin.x, origin.y), (target.x, target.y)) <= 0.5

    return {
        "name": dim.Name,
        "axis": axis,
        "side": side,
        "is_datum": is_datum,
        "metrics": {
            "perimeter_dist": perimeter_dist,
            "text_along_dist": along_dist,
            "across_dev": across_dev,
            "target_x": target.x,
            "target_y": target.y,
            "text_x": text_x,
            "text_y": text_y,
        },
        "checks": {
            "perimeter_ok": perimeter_ok,
            "direction_ok": direction_ok,
            "across_ok": across_ok,
        },
    }


def main():
    target_path = os.environ.get("TD_ORDINATE_SCORE_FILE")
    if not target_path:
        repo_root = os.getcwd()
        target_path = os.path.join(
            repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression.FCStd"
        )
    expected_path = os.environ.get("TD_ORDINATE_EXPECTED_FILE")
    if not expected_path:
        repo_root = os.getcwd()
        expected_path = os.path.join(
            repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression_expected.json"
        )
    if not os.path.exists(target_path):
        print("ERROR: fixture not found:", target_path)
        return 2
    if not os.path.exists(expected_path):
        print("ERROR: expected placement file not found:", expected_path)
        return 2

    with open(expected_path, "r", encoding="utf-8") as handle:
        expected_payload = json.load(handle)
    expected_boxes = expected_payload.get("boxes", [])
    expected_by_name = {entry.get("dim_name"): entry for entry in expected_boxes if entry.get("dim_name")}

    doc = FreeCAD.openDocument(target_path)
    views = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewPart"]
    if not views:
        print("ERROR: no DrawViewPart found")
        return 2
    view = views[0]

    bounds = _collect_view_bounds(view)
    dims = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewOrdinateDimension"]
    if not dims:
        print("ERROR: no DrawViewOrdinateDimension objects found")
        return 2

    scored = []
    for dim in dims:
        data = _score_dim(dim, view, bounds)
        if data:
            scored.append(data)

    if not scored:
        print("ERROR: no scoreable ordinate dimensions")
        return 2

    expected_targets = _expected_targets(bounds)

    print("Ordinate Regression Scorecard")
    print("  file:", target_path)
    print("  expected:", expected_path)
    print("  dims:", len(scored))

    groups = {}
    for item in scored:
        key = (item["axis"], item["side"])
        groups.setdefault(key, []).append(item)

    score = 0.0
    structure_ok = True
    structure_notes = []
    expected_counts = {key: len(points) for key, points in expected_targets.items()}
    actual_counts = {key: len(groups.get(key, [])) for key in expected_counts}
    for key, expected_count in expected_counts.items():
        actual = actual_counts.get(key, 0)
        if actual != expected_count:
            structure_ok = False
            structure_notes.append("group {} expected {} got {}".format(key, expected_count, actual))
    unexpected_groups = [key for key in groups.keys() if key not in expected_counts]
    if unexpected_groups:
        structure_ok = False
        structure_notes.append("unexpected groups {}".format(unexpected_groups))
    if structure_ok:
        score += 20.0

    target_match_ok = True
    target_notes = []
    for key, expected_points in expected_targets.items():
        items = groups.get(key, [])
        actual_points = [(it["metrics"]["target_x"], it["metrics"]["target_y"]) for it in items]
        matches, missing, extra = _match_expected_targets(expected_points, actual_points, tol=0.8)
        if missing or extra or len(matches) != len(expected_points):
            target_match_ok = False
            target_notes.append(
                "group {} match={} missing={} extra={}".format(
                    key, len(matches), missing, extra
                )
            )
    if target_match_ok:
        score += 25.0

    perimeter_fail = []
    direction_fail = []
    across_fail = []
    for item in scored:
        checks = item["checks"]
        if not checks["perimeter_ok"]:
            perimeter_fail.append(item["name"])
        if not checks["direction_ok"]:
            direction_fail.append(item["name"])
        if not checks["across_ok"]:
            across_fail.append(item["name"])

    if not perimeter_fail:
        score += 20.0
    if not direction_fail:
        score += 10.0
    if not across_fail:
        score += 10.0

    expected_box_fail = []
    expected_box_missing = []
    for item in scored:
        expected = expected_by_name.get(item["name"])
        if not expected:
            expected_box_missing.append(item["name"])
            continue
        half_w = 0.5 * float(expected["width"]) + 0.8
        half_h = 0.5 * float(expected["height"]) + 0.8
        dx = abs(float(item["metrics"]["text_x"]) - float(expected["center_x"]))
        dy = abs(float(item["metrics"]["text_y"]) - float(expected["center_y"]))
        if dx > half_w or dy > half_h:
            expected_box_fail.append(item["name"])
    expected_box_ok = (not expected_box_fail) and (not expected_box_missing)
    if expected_box_ok:
        score += 15.0

    datum_by_axis = {}
    for item in scored:
        if item["is_datum"]:
            datum_by_axis[item["axis"]] = True
        print(
            "  - {name} axis={axis} side={side} datum={datum} perimeter={p:.2f} along={a:.2f} across={x:.2f}".format(
                name=item["name"],
                axis=item["axis"],
                side=item["side"],
                datum=item["is_datum"],
                p=item["metrics"]["perimeter_dist"],
                a=item["metrics"]["text_along_dist"],
                x=item["metrics"]["across_dev"],
            )
        )

    datum_ok = datum_by_axis.get(0, False) and datum_by_axis.get(1, False)
    if datum_ok:
        score += 0.0

    print("  checks:")
    print("    structure_ok={} {}".format(structure_ok, "" if structure_ok else "; ".join(structure_notes)))
    print("    target_match_ok={} {}".format(target_match_ok, "" if target_match_ok else "; ".join(target_notes)))
    print("    perimeter_ok={} {}".format(not perimeter_fail, "" if not perimeter_fail else ",".join(perimeter_fail)))
    print("    direction_ok={} {}".format(not direction_fail, "" if not direction_fail else ",".join(direction_fail)))
    print("    across_ok={} {}".format(not across_fail, "" if not across_fail else ",".join(across_fail)))
    print(
        "    expected_boxes_ok={} {}".format(
            expected_box_ok,
            ""
            if expected_box_ok
            else "outside={} missing={}".format(
                ",".join(expected_box_fail) if expected_box_fail else "none",
                ",".join(expected_box_missing) if expected_box_missing else "none",
            ),
        )
    )
    print("    datum_axes_ok={} found={}".format(datum_ok, sorted(datum_by_axis.keys())))

    pass_threshold = 95.0
    print("  overall={:.1f}/100 threshold={:.1f}".format(score, pass_threshold))
    FreeCAD.closeDocument(doc.Name)
    hard_fail = (not structure_ok) or (not target_match_ok) or (not expected_box_ok) or (not datum_ok)
    return 0 if score >= pass_threshold and not hard_fail else 1


exit_code = main()
if exit_code:
    sys.exit(exit_code)
