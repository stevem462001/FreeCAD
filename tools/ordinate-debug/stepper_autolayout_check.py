"""
Run TechDraw ordinate auto-layout checks on the StepperBracket sample file.

Usage (from FreeCAD Python console):
    exec(open('/abs/path/to/stepper_autolayout_check.py').read())
"""

import os

import FreeCAD as App
import FreeCADGui as Gui


def _default_file_path():
    env_path = os.environ.get("TD_ORDINATE_SAMPLE")
    if env_path:
        return env_path

    cwd_candidate = os.path.abspath(
        os.path.join(os.getcwd(), "src", "Mod", "TechDraw", "TDTest", "StepperBracket.FCStd")
    )
    if os.path.exists(cwd_candidate):
        return cwd_candidate

    file_attr = globals().get("__file__")
    if file_attr:
        script_dir = os.path.dirname(os.path.abspath(file_attr))
        repo_candidate = os.path.abspath(
            os.path.join(script_dir, "..", "..", "src", "Mod", "TechDraw", "TDTest", "StepperBracket.FCStd")
        )
        if os.path.exists(repo_candidate):
            return repo_candidate

    raise RuntimeError(
        "Unable to locate StepperBracket.FCStd. Run this script from the FreeCAD repo root "
        "or set TD_ORDINATE_SAMPLE to the sample file path."
    )


FILE_PATH = _default_file_path()


def _collect_view(doc):
    views = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewPart"]
    if not views:
        raise RuntimeError("No TechDraw::DrawViewPart found in document")
    return views[0]


def _link_sub_name(link_sub):
    if not link_sub:
        return ""
    if isinstance(link_sub, tuple):
        subs = link_sub[1]
        if isinstance(subs, (list, tuple)) and subs:
            return str(subs[0])
        return str(subs)
    if isinstance(link_sub, list) and link_sub:
        return _link_sub_name(link_sub[0])
    return ""


def _point_from_sub(view, sub):
    vtx = view.getVertexBySelection(sub)
    if not vtx:
        return None
    return vtx.Point


def _mode_name(mode):
    return {
        0: "Datum-biased",
        1: "Full-span distribution",
    }.get(mode, str(mode))


def _collect_metrics(doc, view):
    dims = []
    for obj in doc.Objects:
        if obj.TypeId != "TechDraw::DrawViewOrdinateDimension":
            continue
        try:
            if obj.OriginReference[0] != view or obj.TargetReference[0] != view:
                continue
        except Exception:
            continue
        dims.append(obj)

    if not dims:
        print("No DrawViewOrdinateDimension objects found")
        return

    pts = []
    rows = []
    for d in dims:
        axis = int(d.Axis) if isinstance(d.Axis, int) else (1 if str(d.Axis).upper() == "Y" else 0)
        o_sub = _link_sub_name(d.OriginReference)
        t_sub = _link_sub_name(d.TargetReference)
        op = _point_from_sub(view, o_sub)
        tp = _point_from_sub(view, t_sub)
        if op is None or tp is None:
            continue
        pts.append(op)
        pts.append(tp)
        off = float(d.BaselineOffset)
        baseline = (op.x + off) if axis == 1 else (op.y - off)
        rows.append(
            {
                "name": d.Name,
                "axis": axis,
                "origin_sub": o_sub,
                "target_sub": t_sub,
                "origin": op,
                "target": tp,
                "baseline": baseline,
                "x": float(d.X),
                "y": float(d.Y),
            }
        )

    if not pts:
        print("No resolvable ordinate vertices found")
        return

    min_x = min(p.x for p in pts)
    max_x = max(p.x for p in pts)
    min_y = min(p.y for p in pts)
    max_y = max(p.y for p in pts)
    center_x = 0.5 * (min_x + max_x)
    center_y = 0.5 * (min_y + max_y)

    groups = {}
    for r in rows:
        if r["axis"] == 1:
            side = 1 if r["baseline"] >= center_x else -1
            edge = max_x if side > 0 else min_x
            base = r["target"].y
            resolved = -r["y"]
        else:
            side = 1 if r["baseline"] >= center_y else -1
            edge = max_y if side > 0 else min_y
            base = r["target"].x
            resolved = r["x"]
        key = (r["axis"], side, r["origin_sub"])
        groups.setdefault(key, []).append(
            {
                "name": r["name"],
                "base": float(base),
                "resolved": float(resolved),
                "baseline": float(r["baseline"]),
                "edge": float(edge),
            }
        )

    print("groups:", len(groups), "dims:", len(rows))
    for key, items in sorted(groups.items(), key=lambda kv: str(kv[0])):
        items.sort(key=lambda e: e["base"])
        overlaps = 0
        for i in range(1, len(items)):
            if items[i]["resolved"] + 1.0e-6 < items[i - 1]["resolved"]:
                overlaps += 1
        inward = 0
        side = key[1]
        for it in items:
            if side > 0 and it["baseline"] + 1.0e-6 < it["edge"]:
                inward += 1
            if side < 0 and it["baseline"] - 1.0e-6 > it["edge"]:
                inward += 1
        print(
            "  key={} count={} overlaps={} inward={} baseline@[{:.3f},{:.3f}]".format(
                key,
                len(items),
                overlaps,
                inward,
                min(i["baseline"] for i in items),
                max(i["baseline"] for i in items),
            )
        )


def _run_mode(doc, view, mode):
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
    prefs.SetInt("LayoutMode", mode)

    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, view.Name)
    Gui.runCommand("TechDraw_OrdinateAutoLayout", 0)
    doc.recompute()

    print("")
    print("=== mode {} ({}) ===".format(mode, _mode_name(mode)))
    _collect_metrics(doc, view)

    Gui.runCommand("Std_Undo", 0)
    doc.recompute()


doc = App.openDocument(FILE_PATH)
App.setActiveDocument(doc.Name)
Gui.ActiveDocument = Gui.getDocument(doc.Name)
view = _collect_view(doc)

print("Opened:", FILE_PATH)
print("Document:", doc.Name, "View:", view.Name)

_run_mode(doc, view, 0)
_run_mode(doc, view, 1)

print("")
print("Done. Document state reverted with undo between modes.")
