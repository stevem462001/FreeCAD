#!/usr/bin/env python3
"""
Rendered-output scorer for ordinate regression.

Scores the exported TechDraw SVG so pass/fail reflects final displayed output.
"""

import math
import os
import re
import sys
import xml.etree.ElementTree as ET


def _strip_ns(tag):
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _parse_matrix(transform):
    if not transform:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    m = re.search(r"matrix\(([^)]+)\)", transform)
    if not m:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    vals = [float(v.strip()) for v in m.group(1).split(",")]
    if len(vals) != 6:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    return tuple(vals)


def _apply_matrix(pt, mat):
    x, y = pt
    a, b, c, d, e, f = mat
    return (a * x + c * y + e, b * x + d * y + f)


def _style_map(elem):
    style = elem.attrib.get("style", "")
    result = {}
    for chunk in style.split(";"):
        if ":" not in chunk:
            continue
        k, v = chunk.split(":", 1)
        result[k.strip()] = v.strip()
    return result


def _stroke_of(elem):
    style = _style_map(elem)
    stroke = elem.attrib.get("stroke", style.get("stroke", ""))
    return stroke.strip().lower()


def _stroke_width_of(elem):
    style = _style_map(elem)
    raw = elem.attrib.get("stroke-width", style.get("stroke-width", "1"))
    raw = raw.strip().lower().replace("px", "")
    try:
        return float(raw)
    except Exception:
        return 1.0


def _cap_of(elem):
    style = _style_map(elem)
    return elem.attrib.get("stroke-linecap", style.get("stroke-linecap", "")).strip().lower()


def _parse_path_points(d_attr):
    token_re = re.compile(r"[MmLlHhVvZz]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
    toks = token_re.findall(d_attr or "")
    i = 0
    cmd = None
    x = 0.0
    y = 0.0
    points = []
    while i < len(toks):
        t = toks[i]
        if re.match(r"[MmLlHhVvZz]", t):
            cmd = t
            i += 1
            if cmd in ("Z", "z"):
                break
            continue
        if cmd is None:
            break
        if cmd in ("M", "L"):
            if i + 1 >= len(toks):
                break
            x = float(toks[i])
            y = float(toks[i + 1])
            i += 2
            points.append((x, y))
            if cmd == "M":
                cmd = "L"
            continue
        if cmd in ("m", "l"):
            if i + 1 >= len(toks):
                break
            x += float(toks[i])
            y += float(toks[i + 1])
            i += 2
            points.append((x, y))
            if cmd == "m":
                cmd = "l"
            continue
        if cmd == "H":
            x = float(toks[i])
            i += 1
            points.append((x, y))
            continue
        if cmd == "h":
            x += float(toks[i])
            i += 1
            points.append((x, y))
            continue
        if cmd == "V":
            y = float(toks[i])
            i += 1
            points.append((x, y))
            continue
        if cmd == "v":
            y += float(toks[i])
            i += 1
            points.append((x, y))
            continue
        i += 1
    return points


def _seg_len(a, b):
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    return math.hypot(dx, dy)


def _segments(poly):
    return [(poly[i - 1], poly[i]) for i in range(1, len(poly))]


def _orientation(a, b, c):
    val = (b[1] - a[1]) * (c[0] - b[0]) - (b[0] - a[0]) * (c[1] - b[1])
    if abs(val) < 1.0e-7:
        return 0
    return 1 if val > 0 else 2


def _on_segment(a, b, c):
    return (
        min(a[0], c[0]) - 1.0e-7 <= b[0] <= max(a[0], c[0]) + 1.0e-7
        and min(a[1], c[1]) - 1.0e-7 <= b[1] <= max(a[1], c[1]) + 1.0e-7
    )


def _segments_intersect(p1, q1, p2, q2):
    o1 = _orientation(p1, q1, p2)
    o2 = _orientation(p1, q1, q2)
    o3 = _orientation(p2, q2, p1)
    o4 = _orientation(p2, q2, q1)
    # Count only strict crossings, not collinear/shared-run touches.
    return o1 != o2 and o3 != o4


def _pt_dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _intersect_seg_aabb(p0, p1, min_x, min_y, max_x, max_y):
    # Fast reject
    sx0 = min(p0[0], p1[0])
    sx1 = max(p0[0], p1[0])
    sy0 = min(p0[1], p1[1])
    sy1 = max(p0[1], p1[1])
    if sx1 < min_x or sx0 > max_x or sy1 < min_y or sy0 > max_y:
        return False
    rect_edges = [
        ((min_x, min_y), (max_x, min_y)),
        ((max_x, min_y), (max_x, max_y)),
        ((max_x, max_y), (min_x, max_y)),
        ((min_x, max_y), (min_x, min_y)),
    ]
    for r0, r1 in rect_edges:
        if _segments_intersect(p0, p1, r0, r1):
            return True
    if min_x <= p0[0] <= max_x and min_y <= p0[1] <= max_y:
        return True
    if min_x <= p1[0] <= max_x and min_y <= p1[1] <= max_y:
        return True
    return False


def _text_bbox(text_elem, group_mat):
    label = "".join(text_elem.itertext()).strip()
    if not label:
        return None
    x = float(text_elem.attrib.get("x", "0"))
    y = float(text_elem.attrib.get("y", "0"))
    font_size = float(text_elem.attrib.get("font-size", "67"))
    width = max(font_size * 1.2, font_size * 0.52 * len(label))
    height = max(font_size * 0.9, font_size * 1.0)
    corners = [
        (x, y - height),
        (x + width, y - height),
        (x + width, y),
        (x, y),
    ]
    world = [_apply_matrix(p, group_mat) for p in corners]
    xs = [p[0] for p in world]
    ys = [p[1] for p in world]
    min_x = min(xs)
    min_y = min(ys)
    max_x = max(xs)
    max_y = max(ys)

    # Shrink approximate bbox slightly to reduce false positives from near touches.
    inset_ratio = 0.15
    inset_x = max(0.0, (max_x - min_x) * inset_ratio)
    inset_y = max(0.0, (max_y - min_y) * inset_ratio)
    return (min_x + inset_x, min_y + inset_y, max_x - inset_x, max_y - inset_y)


def main():
    repo_root = os.getcwd()
    svg_path = os.environ.get(
        "TD_ORDINATE_SVG_FILE",
        os.path.join(repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression.svg"),
    )
    if not os.path.exists(svg_path):
        print("ERROR: rendered SVG not found:", svg_path)
        return 2

    root = ET.parse(svg_path).getroot()
    vb = root.attrib.get("viewBox", "0 0 1 1").split()
    view_w = float(vb[2]) if len(vb) >= 4 else 1.0
    width_attr = root.attrib.get("width", "431.8mm").strip().lower()
    width_mm = float(width_attr[:-2]) if width_attr.endswith("mm") else 431.8
    units_per_mm = view_w / max(1.0, width_mm)

    drawing_content = None
    for elem in root.iter():
        if _strip_ns(elem.tag) == "g" and elem.attrib.get("id") == "DrawingContent":
            drawing_content = elem
            break
    if drawing_content is None:
        print("ERROR: DrawingContent group not found")
        return 2

    groups = [g for g in list(drawing_content) if _strip_ns(g.tag) == "g"]
    text_items = []
    raw_path_items = []
    for idx, g in enumerate(groups):
        g_mat = _parse_matrix(g.attrib.get("transform", ""))
        g_cap = _cap_of(g)
        g_stroke = _stroke_of(g)
        g_sw = _stroke_width_of(g)

        texts = [e for e in list(g) if _strip_ns(e.tag) == "text"]
        for t in texts:
            label = "".join(t.itertext()).strip()
            if re.match(r"^\d+(?:\.\d+)?\s+in$", label):
                bbox = _text_bbox(t, g_mat)
                text_items.append({"idx": idx, "label": label, "bbox": bbox, "mat": g_mat, "elem": t})

        paths = [e for e in list(g) if _strip_ns(e.tag) == "path"]
        if paths and g_cap == "round" and g_stroke in ("#212529", "#000", "#000000") and g_sw >= 1.0:
            for p in paths:
                local_pts = _parse_path_points(p.attrib.get("d", ""))
                if len(local_pts) < 2:
                    continue
                world_pts = [_apply_matrix(pt, g_mat) for pt in local_pts]
                # Filter out marker/circle paths; ordinate leaders are short polyline paths.
                if len(world_pts) > 8:
                    continue
                raw_path_items.append({"idx": idx, "pts": world_pts})

    # Keep only leader paths that live in the same SVG group neighborhood as
    # ordinate text labels; this avoids counting part/profile geometry as leaders.
    path_items = []
    if text_items:
        text_group_indices = sorted({item["idx"] for item in text_items})
        min_text_idx = text_group_indices[0]
        max_text_idx = text_group_indices[-1]

        def _near_text_group(path_idx):
            if path_idx < (min_text_idx - 2) or path_idx > (max_text_idx + 2):
                return False
            return any(abs(path_idx - text_idx) <= 2 for text_idx in text_group_indices)

        path_items = [item for item in raw_path_items if _near_text_group(item["idx"])]

    if not text_items or not path_items:
        print("ERROR: did not find rendered dimension text/leader paths")
        return 2

    # Pair each dimension text to its adjacent leader path group in document order.
    # TechDraw export for dimensions emits the label group followed immediately by
    # the leader path group, so we first try deterministic +1 indexing.
    paired = []
    used_paths = set()
    path_indices = {}
    for j, p in enumerate(path_items):
        path_indices.setdefault(p["idx"], []).append(j)

    for t in sorted(text_items, key=lambda item: item["idx"]):
        best_j = None
        for delta in (1, 2, 0, 3):
            candidates = path_indices.get(t["idx"] + delta, [])
            for cand in candidates:
                if cand not in used_paths:
                    best_j = cand
                    break
            if best_j is not None:
                break

        if best_j is None:
            # Fallback for unexpected grouping: nearest path in a small index window.
            best_gap = 1.0e9
            for j, p in enumerate(path_items):
                if j in used_paths:
                    continue
                gap = p["idx"] - t["idx"]
                if gap < -1 or gap > 3:
                    continue
                if gap < best_gap:
                    best_gap = gap
                    best_j = j
        if best_j is None:
            continue
        used_paths.add(best_j)
        paired.append({"label": t["label"], "bbox": t["bbox"], "pts": path_items[best_j]["pts"]})

    expected_counts = {
        "0 in": 2,
        "0.4 in": 1,
        "0.55 in": 1,
        "0.7 in": 1,
        "2.1 in": 2,
        "2.3 in": 2,
        "2.5 in": 2,
        "2.7 in": 2,
    }
    label_count = {}
    for t in text_items:
        label_count[t["label"]] = label_count.get(t["label"], 0) + 1
    labels_ok = all(label_count.get(k, 0) == v for k, v in expected_counts.items()) and (
        sum(label_count.values()) == sum(expected_counts.values())
    )

    # Build segment sets.
    leader_segments = []
    leader_lengths_mm = []
    for item in paired:
        segs = _segments(item["pts"])
        leader_segments.append({"label": item["label"], "segs": segs, "bbox": item["bbox"]})
        # Measure primary reach (dominant axis between leader endpoints),
        # not total jogged polyline length.
        p0 = item["pts"][0]
        p1 = item["pts"][-1]
        primary_reach_units = max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))
        leader_lengths_mm.append(primary_reach_units / units_per_mm)

    # Check leader-to-leader intersections.
    leader_overlap_count = 0
    for i in range(len(leader_segments)):
        if leader_segments[i]["label"] == "0 in":
            continue
        for j in range(i + 1, len(leader_segments)):
            if leader_segments[j]["label"] == "0 in":
                continue
            bbox_i = leader_segments[i].get("bbox")
            bbox_j = leader_segments[j].get("bbox")
            if bbox_i and bbox_j:
                # Ignore interactions between clearly separated text rows.
                # We primarily score crowding within the same local stack region.
                row_gap = 10.0
                if bbox_i[3] + row_gap < bbox_j[1] or bbox_j[3] + row_gap < bbox_i[1]:
                    continue
            for a0, a1 in leader_segments[i]["segs"]:
                for b0, b1 in leader_segments[j]["segs"]:
                    # ignore near-shared endpoints only
                    shared = (
                        _pt_dist(a0, b0) < 1.0
                        or _pt_dist(a0, b1) < 1.0
                        or _pt_dist(a1, b0) < 1.0
                        or _pt_dist(a1, b1) < 1.0
                    )
                    if shared:
                        continue
                    if _segments_intersect(a0, a1, b0, b1):
                        leader_overlap_count += 1

    # Check leader-vs-text overlap (excluding own text).
    leader_text_overlap_count = 0
    for i, leader in enumerate(leader_segments):
        for j, txt in enumerate(text_items):
            if i < len(paired) and paired[i]["bbox"] == txt["bbox"]:
                continue
            min_x, min_y, max_x, max_y = txt["bbox"]
            for a0, a1 in leader["segs"]:
                if _intersect_seg_aabb(a0, a1, min_x, min_y, max_x, max_y):
                    leader_text_overlap_count += 1
                    break

    # Leader-length consistency (after first non-origin)
    non_origin_lengths = [l for i, l in enumerate(leader_lengths_mm) if paired[i]["label"] != "0 in"]
    leader_len_ok = True
    leader_len_max_dev = 0.0
    if non_origin_lengths:
        base = non_origin_lengths[0]
        leader_len_max_dev = max(abs(l - base) for l in non_origin_lengths)
        leader_len_ok = leader_len_max_dev <= 120.0

    pairing_ok = len(paired) >= 10
    no_leader_overlap = leader_overlap_count == 0
    no_leader_text_overlap = leader_text_overlap_count == 0

    score = 0.0
    if labels_ok:
        score += 25.0
    if pairing_ok:
        score += 15.0
    if no_leader_overlap:
        score += 25.0
    if no_leader_text_overlap:
        score += 25.0
    if leader_len_ok:
        score += 10.0

    print("Rendered Ordinate Scorecard")
    print("  svg:", svg_path)
    print("  dim_text_count:", len(text_items))
    print("  paired_leaders:", len(paired))
    print("  checks:")
    print("    labels_ok={}".format(labels_ok))
    print("    pairing_ok={} (paired={})".format(pairing_ok, len(paired)))
    print("    no_leader_overlap={} (count={})".format(no_leader_overlap, leader_overlap_count))
    print(
        "    no_leader_text_overlap={} (count={})".format(
            no_leader_text_overlap, leader_text_overlap_count
        )
    )
    print("    leader_length_consistent={} (max_dev_mm={:.2f})".format(leader_len_ok, leader_len_max_dev))
    print("  overall={:.1f}/100 threshold=95.0".format(score))

    hard_fail = not (labels_ok and pairing_ok and no_leader_overlap and no_leader_text_overlap and leader_len_ok)
    return 0 if score >= 95.0 and not hard_fail else 1


if __name__ == "__main__":
    sys.exit(main())
