#!/usr/bin/env python3
"""
Generate a deterministic ordinate-dimension regression fixture.

Fixture rules:
- 5 in x 3 in rectangular plate.
- Datum at lower-left part corner.
- At least one base X and one base Y ordinate dimension.
- Left-side vertical feature group (Y-axis dimensions).
- Two horizontal feature groups 2 in apart:
  - one dimensioned from top perimeter (X-axis)
  - one dimensioned from bottom perimeter (X-axis)
- 1 in perimeter offset from the part edge for baseline placement.

Usage:
    ./build/release/bin/FreeCADCmd tools/ordinate-debug/generate-ordinate-regression-doc.py
"""

import os
import sys
import json
import xml.etree.ElementTree as ET

import FreeCAD
import Part

INCH = 25.4
PART_WIDTH = 5.0 * INCH
PART_HEIGHT = 3.0 * INCH
PERIMETER_OFFSET = 1.0 * INCH
HOLE_RADIUS = 1.8
CENTER_MARK_HALF = 1.4

# Feature centers in model-space millimeters.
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
TOP_ROW_Y = BOTTOM_ROW_Y + (2.0 * INCH)  # required 2 in separation
JOG_STEP = 8.0


def _repo_root():
    script_path = globals().get("__file__")
    if script_path:
        return os.path.abspath(os.path.join(os.path.dirname(script_path), "..", ".."))
    return os.path.abspath(os.getcwd())


def _load_test_utils():
    sys.path.insert(0, os.path.join(_repo_root(), "build", "release", "Mod", "TechDraw"))
    from TDTest.TechDrawTestUtilities import createPageWithSVGTemplate  # noqa: WPS433

    return createPageWithSVGTemplate


def _mm_from_svg_length(value):
    text = str(value).strip().lower()
    if text.endswith("mm"):
        return float(text[:-2])
    if text.endswith("in"):
        return float(text[:-2]) * INCH
    if text.endswith("px"):
        return float(text[:-2]) * (INCH / 96.0)
    return float(text)


def _collect_projected_vertices(view):
    vertices = {}
    for idx in range(0, 800):
        name = "Vertex{}".format(idx)
        try:
            vertex = view.getVertexByIndex(idx)
        except Exception:
            continue
        if not vertex:
            continue
        point = vertex.Point
        key = (round(point.x, 6), round(point.y, 6))
        if key not in vertices:
            # Keep the view's native projected coordinates (Y-up in app space).
            vertices[key] = (name, FreeCAD.Vector(point.x, point.y, point.z))
    return {name: point for name, point in vertices.values()}


def _find_vertex_near(vertex_map, x, y, tol=0.60):
    best_name = ""
    best_dist = 1.0e9
    for name, point in vertex_map.items():
        dist = ((point.x - x) ** 2 + (point.y - y) ** 2) ** 0.5
        if dist < best_dist:
            best_dist = dist
            best_name = name
    if best_dist > tol:
        raise RuntimeError("No vertex within {:.3f} of ({:.3f}, {:.3f})".format(tol, x, y))
    return best_name


def _set_link_sub(dim, prop_name, view, sub_name):
    setattr(dim, prop_name, (view, [sub_name]))


def _add_ordinate_dim(doc,
                      page,
                      view,
                      vertex_map,
                      bounds,
                      datum_name,
                      target_name,
                      axis,
                      baseline_side,
                      across_shift,
                      text_clear):
    dim_name = doc.getUniqueObjectName("OrdinateDimension")
    dim = doc.addObject("TechDraw::DrawViewOrdinateDimension", dim_name)
    page.addView(dim)
    _set_link_sub(dim, "OriginReference", view, datum_name)
    _set_link_sub(dim, "TargetReference", view, target_name)
    dim.Axis = "Y" if axis == 1 else "X"
    dim.MeasureType = "Projected"
    view_scale = float(getattr(view, "Scale", 1.0))
    if abs(view_scale) <= 1.0e-9:
        view_scale = 1.0

    origin = vertex_map[datum_name]
    target = vertex_map[target_name]
    perimeter_offset = PERIMETER_OFFSET

    if axis == 1:
        baseline = bounds["max_x"] + perimeter_offset if baseline_side > 0 else bounds["min_x"] - perimeter_offset
        dim.BaselineOffset = baseline - origin.x
        dim.X = (baseline + baseline_side * text_clear) * view_scale
        dim.Y = (target.y + across_shift) * view_scale
    else:
        # In app-space Y-up: top is max_y, bottom is min_y.
        baseline = bounds["max_y"] + perimeter_offset if baseline_side > 0 else bounds["min_y"] - perimeter_offset
        # Canonical X-ordinate offset mapping:
        # baseline_y = origin_y - BaselineOffset
        dim.BaselineOffset = origin.y - baseline
        dim.X = (target.x + across_shift) * view_scale
        dim.Y = (baseline + baseline_side * text_clear) * view_scale

    dim.StackIndex = 0 if abs(across_shift) < 1.0e-6 else 1
    return dim


def _format_inches(mm_value):
    inches = mm_value / INCH
    text = "{:.2f}".format(inches).rstrip("0").rstrip(".")
    return "{} in".format(text if text else "0")


def _estimate_text_box_from_dim(dim, axis, text_value_mm, view_scale):
    # Approximate rendered text footprint in page mm using actual placed text center.
    text_label = _format_inches(text_value_mm)
    font_size = 5.0
    char_width = 0.58 * font_size
    text_width = max(font_size * 2.0, char_width * len(text_label))
    text_height = font_size
    padding = 1.2
    scale = view_scale if abs(view_scale) > 1.0e-9 else 1.0
    center_x = float(dim.X) / scale
    center_y = float(dim.Y) / scale

    if axis == 1:
        width = text_width + 2.0 * padding
        height = text_height + 2.0 * padding
    else:
        # Rotated X-ordinate text: long axis is vertical in page coordinates.
        width = text_height + 2.0 * padding
        height = text_width + 2.0 * padding

    return {
        "center_x": center_x,
        "center_y": center_y,
        "width": width,
        "height": height,
        "label": text_label,
        "axis": axis,
    }


def _add_expected_boxes_as_cosmetics(view, expected_boxes):
    view.clearCosmeticEdges()
    for box in expected_boxes:
        half_w = 0.5 * box["width"]
        half_h = 0.5 * box["height"]
        x0 = box["center_x"] - half_w
        x1 = box["center_x"] + half_w
        y0 = box["center_y"] - half_h
        y1 = box["center_y"] + half_h

        # Cosmetic edges use view coordinates with opposite Y direction
        # to DrawViewDimension's X/Y property convention.
        p1 = FreeCAD.Vector(x0, -y0, 0.0)
        p2 = FreeCAD.Vector(x1, -y0, 0.0)
        p3 = FreeCAD.Vector(x1, -y1, 0.0)
        p4 = FreeCAD.Vector(x0, -y1, 0.0)

        tags = [
            view.makeCosmeticLine(p1, p2),
            view.makeCosmeticLine(p2, p3),
            view.makeCosmeticLine(p3, p4),
            view.makeCosmeticLine(p4, p1),
        ]
        for tag in tags:
            ce = view.getCosmeticEdge(tag)
            fmt = dict(ce.Format)
            fmt["style"] = 0
            fmt["weight"] = 0.6
            fmt["color"] = (0.0, 1.0, 0.0, 1.0)
            fmt["visible"] = True
            ce.Format = fmt


def main():
    createPageWithSVGTemplate = _load_test_utils()
    repo = _repo_root()
    out_dir = os.path.join(repo, "tools", "ordinate-debug", "results")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "OrdinatePlacementRegression.FCStd")
    expected_json_path = os.path.join(out_dir, "OrdinatePlacementRegression_expected.json")

    doc_name = "OrdinatePlacementRegression"
    if doc_name in FreeCAD.listDocuments():
        FreeCAD.closeDocument(doc_name)
    doc = FreeCAD.newDocument(doc_name)
    FreeCAD.setActiveDocument(doc_name)

    plate = Part.makeBox(PART_WIDTH, PART_HEIGHT, 6.0)

    center_pts = []
    center_pts.extend([(LEFT_COLUMN_X, y) for y in LEFT_COLUMN_YS])
    center_pts.extend([(x, TOP_ROW_Y) for x in ROW_XS])
    center_pts.extend([(x, BOTTOM_ROW_Y) for x in ROW_XS])

    for cx, cy in center_pts:
        hole = Part.makeCylinder(
            HOLE_RADIUS,
            6.0,
            FreeCAD.Vector(cx, cy, 0.0),
            FreeCAD.Vector(0.0, 0.0, 1.0),
        )
        plate = plate.cut(hole)

    edges = []
    for cx, cy in center_pts:
        center = FreeCAD.Vector(cx, cy, 0.0)
        edges.append(Part.makeLine(FreeCAD.Vector(cx - CENTER_MARK_HALF, cy, 0.0), center))
        edges.append(Part.makeLine(center, FreeCAD.Vector(cx + CENTER_MARK_HALF, cy, 0.0)))
        edges.append(Part.makeLine(FreeCAD.Vector(cx, cy - CENTER_MARK_HALF, 0.0), center))
        edges.append(Part.makeLine(center, FreeCAD.Vector(cx, cy + CENTER_MARK_HALF, 0.0)))
    markers = Part.Compound(edges)

    plate_obj = doc.addObject("Part::Feature", "Plate")
    plate_obj.Shape = plate
    center_obj = doc.addObject("Part::Feature", "Centers")
    center_obj.Shape = markers

    page = createPageWithSVGTemplate(doc)
    # Use a 17x11 sheet (ANSI B landscape) for clearer on-page preview.
    template_path = os.path.join(repo, "src", "Mod", "TechDraw", "Templates", "ASME", "ANSIB_Landscape.svg")
    if hasattr(doc, "Template") and os.path.exists(template_path):
        doc.Template.Template = template_path
        page.Template = doc.Template
    page.Scale = 1.0
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate_obj, center_obj]
    view.Direction = FreeCAD.Vector(0.0, 0.0, 1.0)
    view.Scale = 1.0
    view.X = 200
    view.Y = 140
    page.Visibility = True
    view.Visibility = True
    plate_obj.Visibility = True
    center_obj.Visibility = True
    doc.recompute()

    vertex_map = _collect_projected_vertices(view)
    xs = [p.x for p in vertex_map.values()]
    ys = [p.y for p in vertex_map.values()]
    bounds = {
        "min_x": min(xs),
        "max_x": max(xs),
        "min_y": min(ys),
        "max_y": max(ys),
    }

    def model_to_view(x_model, y_model):
        return bounds["min_x"] + x_model, bounds["min_y"] + y_model

    datum_name = _find_vertex_near(vertex_map, *model_to_view(0.0, 0.0), tol=0.60)

    left_targets = [
        _find_vertex_near(vertex_map, *model_to_view(LEFT_COLUMN_X, y), tol=0.60)
        for y in LEFT_COLUMN_YS
    ]
    top_targets = [
        _find_vertex_near(vertex_map, *model_to_view(x, TOP_ROW_Y), tol=0.60)
        for x in ROW_XS
    ]
    bottom_targets = [
        _find_vertex_near(vertex_map, *model_to_view(x, BOTTOM_ROW_Y), tol=0.60)
        for x in ROW_XS
    ]

    expected_boxes = []

    def add_dim(origin_name, target_name, axis, baseline_side, across_shift=0.0):
        dim = _add_ordinate_dim(
            doc,
            page,
            view,
            vertex_map,
            bounds,
            origin_name,
            target_name,
            axis=axis,
            baseline_side=baseline_side,
            across_shift=across_shift,
            text_clear=12.0,
        )
        origin = vertex_map[origin_name]
        target = vertex_map[target_name]
        text_value_mm = abs(target.y - origin.y) if axis == 1 else abs(target.x - origin.x)
        box = _estimate_text_box_from_dim(dim, axis=axis, text_value_mm=text_value_mm, view_scale=float(view.Scale))
        box["dim_name"] = dim.Name
        expected_boxes.append(box)
        return dim

    # Base ordinate dimensions (required): Y then X.
    add_dim(
        datum_name, datum_name,
        axis=1, baseline_side=-1
    )
    add_dim(
        datum_name, datum_name,
        axis=0, baseline_side=-1
    )

    # Left vertical feature group (Y ordinate, left side baseline).
    for idx, target in enumerate(left_targets):
        add_dim(
            datum_name, target,
            axis=1, baseline_side=-1, across_shift=(idx * JOG_STEP)
        )

    # Top horizontal group (X ordinate, top side baseline).
    for idx, target in enumerate(top_targets):
        add_dim(
            datum_name, target,
            axis=0, baseline_side=1, across_shift=(idx * JOG_STEP)
        )

    # Bottom horizontal group (X ordinate, bottom side baseline).
    for idx, target in enumerate(bottom_targets):
        add_dim(
            datum_name, target,
            axis=0, baseline_side=-1, across_shift=(idx * JOG_STEP)
        )

    _add_expected_boxes_as_cosmetics(view, expected_boxes)

    doc.recompute()
    template_width_mm = None
    template_height_mm = None
    try:
        root = ET.parse(template_path).getroot()
        template_width_mm = _mm_from_svg_length(root.attrib.get("width", "0"))
        template_height_mm = _mm_from_svg_length(root.attrib.get("height", "0"))
    except Exception:
        pass

    with open(expected_json_path, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "boxes": expected_boxes,
                "template": {
                    "path": template_path,
                    "width_mm": template_width_mm,
                    "height_mm": template_height_mm,
                },
            },
            handle,
            indent=2,
        )
    doc.saveAs(out_path)
    print("Saved:", out_path)
    print("Saved:", expected_json_path)


if __name__ == "__main__":
    main()
