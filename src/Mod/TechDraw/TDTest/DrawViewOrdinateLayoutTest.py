import os
import re
import tempfile
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui as Gui
import Part
import unittest
import uuid
from PySide import QtCore

from .TechDrawTestUtilities import createPageWithSVGTemplate


class DrawViewOrdinateLayoutTest(unittest.TestCase):
    def setUp(self):
        self.doc_name = "TDOrdinateLayoutTest_{}".format(uuid.uuid4().hex[:8])
        FreeCAD.newDocument(self.doc_name)
        FreeCAD.setActiveDocument(self.doc_name)
        FreeCAD.ActiveDocument = FreeCAD.getDocument(self.doc_name)
        self.document = FreeCAD.ActiveDocument

        self._build_test_part()
        self.page = createPageWithSVGTemplate(self.document)
        self.page.Scale = 4.0

        self.view = self.document.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.document.Plate]
        self.view.Direction = FreeCAD.Vector(0, 0, 1)
        self.view.X = 120
        self.view.Y = 140
        self.document.recompute()
        self._wait(1200)

        self.vertex_map = self._collect_projected_vertices(self.view)
        self.assertGreaterEqual(len(self.vertex_map), 8)
        self.bounds = self._compute_bounds_from_vertex_map(self.vertex_map)

        self.ordinate_dims = []
        self._create_crowded_ordinate_set()
        self.document.recompute()
        self._wait(400)

    def tearDown(self):
        if hasattr(self, "doc_name") and self.doc_name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc_name)

    def _wait(self, milliseconds):
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        loop.exec_()

    def _build_test_part(self):
        pts = [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(120, 0, 0),
            FreeCAD.Vector(120, 80, 0),
            FreeCAD.Vector(95, 80, 0),
            FreeCAD.Vector(95, 62, 0),
            FreeCAD.Vector(78, 62, 0),
            FreeCAD.Vector(78, 80, 0),
            FreeCAD.Vector(54, 80, 0),
            FreeCAD.Vector(54, 58, 0),
            FreeCAD.Vector(36, 58, 0),
            FreeCAD.Vector(36, 80, 0),
            FreeCAD.Vector(0, 80, 0),
            FreeCAD.Vector(0, 0, 0),
        ]
        wire = Part.makePolygon(pts)
        face = Part.Face(wire)
        solid = face.extrude(FreeCAD.Vector(0, 0, 6))
        plate = self.document.addObject("Part::Feature", "Plate")
        plate.Shape = solid

    def _collect_projected_vertices(self, view):
        vertices = {}
        for idx in range(0, 400):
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
                vertices[key] = (name, FreeCAD.Vector(point.x, -point.y, point.z))
        return {name: point for name, point in vertices.values()}

    def _compute_bounds_from_vertex_map(self, vertex_map):
        xs = [p.x for p in vertex_map.values()]
        ys = [p.y for p in vertex_map.values()]

        class _Bounds:
            pass

        bounds = _Bounds()
        bounds.MinX = min(xs)
        bounds.MaxX = max(xs)
        bounds.MinY = min(ys)
        bounds.MaxY = max(ys)
        return bounds

    def _set_link_sub(self, dim, prop_name, view, sub_name):
        setattr(dim, prop_name, (view, [sub_name]))

    def _unpack_link_sub(self, value):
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

    def _axis_index(self, dim):
        axis = dim.Axis
        if isinstance(axis, int):
            return axis
        axis_str = str(axis)
        return 1 if axis_str.upper() == "Y" else 0

    def _as_float(self, value):
        if hasattr(value, "Value"):
            return float(value.Value)
        return float(value)

    def _baseline_from_offset(self, axis, origin_point, offset):
        offset_value = self._as_float(offset)
        return origin_point.x + offset_value if axis == 1 else origin_point.y - offset_value

    def _offset_for_side(self, axis, origin_point, side):
        margin = 12.0
        if axis == 1:
            baseline = self.bounds.MaxX + margin if side > 0 else self.bounds.MinX - margin
            return baseline - origin_point.x
        baseline = self.bounds.MaxY + margin if side > 0 else self.bounds.MinY - margin
        return origin_point.y - baseline

    def _create_ordinate_dim(self, origin_name, target_name, axis, side):
        dim_name = self.document.getUniqueObjectName("OrdinateDimension")
        dim = self.document.addObject("TechDraw::DrawViewOrdinateDimension", dim_name)
        self.page.addView(dim)
        self._set_link_sub(dim, "OriginReference", self.view, origin_name)
        self._set_link_sub(dim, "TargetReference", self.view, target_name)
        dim.Axis = "Y" if axis == 1 else "X"
        dim.MeasureType = "Projected"
        origin_point = self.vertex_map[origin_name]
        dim.BaselineOffset = self._offset_for_side(axis, origin_point, side)

        center_x = (self.bounds.MinX + self.bounds.MaxX) * 0.5
        center_y = (self.bounds.MinY + self.bounds.MaxY) * 0.5
        dim.X = center_x
        dim.Y = -center_y
        dim.StackIndex = 0
        self.ordinate_dims.append(dim)
        return dim

    def _create_crowded_ordinate_set(self):
        sorted_vertices = sorted(
            self.vertex_map.items(),
            key=lambda kv: (kv[1].x, kv[1].y),
        )
        datum_name = sorted_vertices[0][0]

        center_x = (self.bounds.MinX + self.bounds.MaxX) * 0.5
        center_y = (self.bounds.MinY + self.bounds.MaxY) * 0.5

        # Datums define true X=0 / Y=0 for each ordinate axis.
        self._create_ordinate_dim(datum_name, datum_name, axis=0, side=-1)
        self._create_ordinate_dim(datum_name, datum_name, axis=1, side=-1)

        targets = [name for name, _ in sorted_vertices[1:]]
        for target_name in targets:
            target = self.vertex_map[target_name]
            side_for_y_ord = 1 if target.y >= center_y else -1
            side_for_x_ord = 1 if target.x >= center_x else -1
            self._create_ordinate_dim(datum_name, target_name, axis=1, side=side_for_y_ord)
            self._create_ordinate_dim(datum_name, target_name, axis=0, side=side_for_x_ord)

    def _collect_layout_groups(self):
        center_x = (self.bounds.MinX + self.bounds.MaxX) * 0.5
        center_y = (self.bounds.MinY + self.bounds.MaxY) * 0.5
        scale = self._as_float(getattr(self.view, "Scale", 1.0))
        if abs(scale) <= 1.0e-9:
            scale = 1.0
        groups = {}

        for order, dim in enumerate(self.ordinate_dims):
            axis = self._axis_index(dim)
            _, origin_name = self._unpack_link_sub(dim.OriginReference)
            _, target_name = self._unpack_link_sub(dim.TargetReference)
            origin = self.vertex_map[origin_name]
            target = self.vertex_map[target_name]

            baseline = self._as_float(self._baseline_from_offset(axis, origin, dim.BaselineOffset))
            if axis == 1:
                side = 1 if baseline >= center_x else -1
                edge = self._as_float(self.bounds.MaxX if side > 0 else self.bounds.MinX)
                across = self._as_float(target.y)
                resolved = self._as_float(-dim.Y) / scale
                span = self._as_float(self.bounds.MaxY - self.bounds.MinY)
            else:
                side = 1 if baseline >= center_y else -1
                edge = self._as_float(self.bounds.MaxY if side > 0 else self.bounds.MinY)
                across = self._as_float(target.x)
                resolved = self._as_float(dim.X) / scale
                span = self._as_float(self.bounds.MaxX - self.bounds.MinX)

            key = (axis, side, origin_name)
            groups.setdefault(key, []).append(
                {
                    "order": order,
                    "side": side,
                    "baseline": baseline,
                    "edge": edge,
                    "distance": abs(baseline - edge),
                    "base": across,
                    "resolved": resolved,
                    "datum": origin_name == target_name,
                    "span": span,
                }
            )

        return groups

    def _assert_common_layout_rules(self, groups):
        self.assertGreaterEqual(len(groups), 2)
        for key, entries in groups.items():
            if len(entries) < 2:
                continue
            entries.sort(key=lambda e: (e["base"], e["order"]))

            for idx in range(1, len(entries)):
                self.assertGreaterEqual(
                    entries[idx]["resolved"] + 1.0e-6,
                    entries[idx - 1]["resolved"],
                    msg="monotonic fail key={} prev={} curr={}".format(
                        key, entries[idx - 1], entries[idx]
                    ),
                )

            distances = [e["distance"] for e in entries]
            self.assertLessEqual(
                max(distances) - min(distances),
                1.0e-4,
                msg="baseline-distance mismatch key={} entries={}".format(key, entries),
            )

            for item in entries:
                if item["side"] > 0:
                    self.assertGreaterEqual(
                        item["baseline"] + 1.0e-6,
                        item["edge"],
                        msg="outside-side fail key={} item={}".format(key, item),
                    )
                else:
                    self.assertLessEqual(
                        item["baseline"] - 1.0e-6,
                        item["edge"],
                        msg="outside-side fail key={} item={}".format(key, item),
                    )

    def _run_autolayout(self, layout_mode):
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
        prefs.SetInt("LayoutMode", layout_mode)
        prefs.SetInt("FixedDirectionX", 0)  # Right (+X)
        prefs.SetInt("FixedDirectionY", 0)  # Up (+Y)
        prefs.SetFloat("TextClearance", 3.0)

        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(self.document.Name, self.view.Name)
        Gui.runCommand("TechDraw_OrdinateAutoLayout", 0)
        self.document.recompute()
        self._wait(500)

    def testDatumBiasedLayoutRules(self):
        self._run_autolayout(layout_mode=0)
        groups = self._collect_layout_groups()
        self._assert_common_layout_rules(groups)

        for entries in groups.values():
            for item in entries:
                if item["datum"]:
                    delta = item["resolved"] - item["base"]
                    self.assertAlmostEqual(delta, 0.0, delta=1.0e-4, msg="datum drift item={}".format(item))

    def testFullSpanDistributionRules(self):
        self._run_autolayout(layout_mode=1)
        groups = self._collect_layout_groups()
        self._assert_common_layout_rules(groups)

        for entries in groups.values():
            if len(entries) < 3:
                continue
            resolved = [item["resolved"] for item in entries]
            span = max(resolved) - min(resolved)
            available = entries[0]["span"]
            self.assertGreaterEqual(span, available * 0.45)


class DrawViewOrdinateBatchCommandTest(unittest.TestCase):
    def setUp(self):
        self.doc_name = "TDOrdinateBatchCmd_{}".format(uuid.uuid4().hex[:8])
        FreeCAD.newDocument(self.doc_name)
        FreeCAD.setActiveDocument(self.doc_name)
        FreeCAD.ActiveDocument = FreeCAD.getDocument(self.doc_name)
        self.document = FreeCAD.ActiveDocument

        self._build_test_part()
        self.page = createPageWithSVGTemplate(self.document)
        self.page.Scale = 4.0

        self.view = self.document.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.document.Plate]
        self.view.Direction = FreeCAD.Vector(0, 0, 1)
        self.view.X = 120
        self.view.Y = 140
        self.document.recompute()
        self._wait(1200)

        self.vertex_names = self._collect_projected_vertices(self.view)
        self.assertGreaterEqual(len(self.vertex_names), 3)

    def tearDown(self):
        Gui.Selection.clearSelection()
        if hasattr(self, "doc_name") and self.doc_name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc_name)

    def _wait(self, milliseconds):
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        loop.exec_()

    def _build_test_part(self):
        pts = [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(60, 0, 0),
            FreeCAD.Vector(60, 30, 0),
            FreeCAD.Vector(40, 30, 0),
            FreeCAD.Vector(40, 50, 0),
            FreeCAD.Vector(0, 50, 0),
            FreeCAD.Vector(0, 0, 0),
        ]
        wire = Part.makePolygon(pts)
        face = Part.Face(wire)
        solid = face.extrude(FreeCAD.Vector(0, 0, 6))
        plate = self.document.addObject("Part::Feature", "Plate")
        plate.Shape = solid

    def _collect_projected_vertices(self, view):
        vertices = {}
        for idx in range(0, 200):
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
                vertices[key] = (name, FreeCAD.Vector(point.x, -point.y, point.z))
        return [name for name, _ in vertices.values()]

    def _unpack_link_sub(self, value):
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

    def testHorizontalBatchCommandCreatesNativeOrdinateObjects(self):
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
        prefs.SetInt("LayoutMode", 0)
        prefs.SetInt("FixedDirectionX", 0)  # Right (+X)
        prefs.SetInt("FixedDirectionY", 0)  # Up (+Y)

        before_native = len(
            [
                obj
                for obj in self.document.Objects
                if obj.TypeId == "TechDraw::DrawViewOrdinateDimension"
            ]
        )

        Gui.Selection.clearSelection()
        for sub_name in self.vertex_names[:3]:
            Gui.Selection.addSelection(self.document.Name, self.view.Name, sub_name)

        Gui.runCommand("TechDraw_HorizontalOrdinateDimension", 0)
        self.document.recompute()
        self._wait(500)

        native_dims = [
            obj
            for obj in self.document.Objects
            if obj.TypeId == "TechDraw::DrawViewOrdinateDimension"
        ]
        self.assertEqual(len(native_dims) - before_native, 3)

        legacy_ordinate_dims = [
            obj
            for obj in self.document.Objects
            if obj.TypeId == "TechDraw::DrawViewDimension"
            and str(obj.Label).startswith("Ordinate")
        ]
        self.assertEqual(legacy_ordinate_dims, [])

        for dim in native_dims[-3:]:
            axis_value = dim.Axis
            self.assertTrue(axis_value == 0 or str(axis_value).upper() == "X")
            origin_obj, origin_sub = self._unpack_link_sub(dim.OriginReference)
            target_obj, target_sub = self._unpack_link_sub(dim.TargetReference)
            self.assertEqual(origin_obj.Name, self.view.Name)
            self.assertEqual(target_obj.Name, self.view.Name)
            self.assertTrue(origin_sub.startswith("Vertex"))
            self.assertTrue(target_sub.startswith("Vertex"))


class DrawViewOrdinateStepperBracketTest(unittest.TestCase):
    def setUp(self):
        fixture_path = os.path.join(os.path.dirname(__file__), "StepperBracket.FCStd")
        self.assertTrue(os.path.exists(fixture_path), msg="Missing StepperBracket fixture")

        fixture_doc = FreeCAD.openDocument(fixture_path)
        source_body = fixture_doc.getObject("Body")
        self.assertIsNotNone(source_body)
        source_shape = source_body.Shape.copy()
        FreeCAD.closeDocument(fixture_doc.Name)
        self._wait(200)

        profile = {
            "datum": "Vertex1",
            "Y_left": [
                "Vertex24",
                "Vertex9",
                "Vertex6",
                "Vertex12",
                "Vertex27",
                "Vertex18",
                "Vertex2",
            ],
            "Y_right": [
                "Vertex30",
                "Vertex21",
            ],
            "X_top": [],
            "X_bottom": [
                "Vertex27",
                "Vertex18",
                "Vertex15",
                "Vertex21",
                "Vertex6",
                "Vertex0",
            ],
            "perimeter": 31.75,
        }

        self.doc_name = "TDOrdinateStepper_{}".format(uuid.uuid4().hex[:8])
        FreeCAD.newDocument(self.doc_name)
        FreeCAD.setActiveDocument(self.doc_name)
        FreeCAD.ActiveDocument = FreeCAD.getDocument(self.doc_name)
        self.document = FreeCAD.ActiveDocument

        self.plate = self.document.addObject("Part::Feature", "Plate")
        self.plate.Shape = source_shape

        self.page = createPageWithSVGTemplate(self.document)
        self.page.Scale = 1.0
        self.view = self.document.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.plate]
        self.view.Direction = FreeCAD.Vector(0.0, 0.0, -1.0)
        self.view.XDirection = FreeCAD.Vector(0.0, 1.0, 0.0)
        self.view.Scale = 1.0
        self.view.X = 228.6
        self.view.Y = 151.884606
        self.document.recompute()

        Gui.activateWorkbench("TechDrawWorkbench")
        self._wait(1200)

        self.vertex_map = self._collect_projected_vertices(self.view)
        if len(self.vertex_map) < 8:
            self.document.recompute()
            self._wait(1200)
            self.vertex_map = self._collect_projected_vertices(self.view)
        self.assertGreaterEqual(len(self.vertex_map), 8)
        self.bounds = self._compute_bounds_from_vertex_map(self.vertex_map)

        self._create_profile_ordinates(profile)
        self.document.recompute()
        self._wait(400)

    def tearDown(self):
        Gui.Selection.clearSelection()
        if hasattr(self, "doc_name") and self.doc_name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc_name)
            self._wait(200)

    def _wait(self, milliseconds):
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        loop.exec_()

    def _collect_projected_vertices(self, view):
        vertices = {}
        for idx in range(0, 500):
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
                vertices[key] = (name, FreeCAD.Vector(point.x, -point.y, point.z))
        return {name: point for name, point in vertices.values()}

    def _compute_bounds_from_vertex_map(self, vertex_map):
        xs = [p.x for p in vertex_map.values()]
        ys = [p.y for p in vertex_map.values()]

        class _Bounds:
            pass

        bounds = _Bounds()
        bounds.MinX = min(xs)
        bounds.MaxX = max(xs)
        bounds.MinY = min(ys)
        bounds.MaxY = max(ys)
        return bounds

    def _unpack_link_sub(self, value):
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

    def _axis_index(self, dim):
        axis = dim.Axis
        if isinstance(axis, int):
            return axis
        axis_str = str(axis)
        return 1 if axis_str.upper() == "Y" else 0

    def _as_float(self, value):
        if hasattr(value, "Value"):
            return float(value.Value)
        return float(value)

    def _baseline_from_offset(self, axis, origin_point, offset):
        offset_value = self._as_float(offset)
        return origin_point.x + offset_value if axis == 1 else origin_point.y - offset_value

    def _set_link_sub(self, dim, prop_name, view, sub_name):
        setattr(dim, prop_name, (view, [sub_name]))

    def _offset_for_side(self, axis, origin_point, side, margin):
        if axis == 1:
            baseline = self.bounds.MaxX + margin if side > 0 else self.bounds.MinX - margin
            return baseline - origin_point.x
        baseline = self.bounds.MaxY + margin if side > 0 else self.bounds.MinY - margin
        return origin_point.y - baseline

    def _create_ordinate_dim(self, origin_name, target_name, axis, side, margin):
        dim_name = self.document.getUniqueObjectName("OrdinateDimension")
        dim = self.document.addObject("TechDraw::DrawViewOrdinateDimension", dim_name)
        self.page.addView(dim)
        self._set_link_sub(dim, "OriginReference", self.view, origin_name)
        self._set_link_sub(dim, "TargetReference", self.view, target_name)
        dim.Axis = "Y" if axis == 1 else "X"
        dim.MeasureType = "Projected"
        origin_point = self.vertex_map[origin_name]
        dim.BaselineOffset = self._offset_for_side(axis, origin_point, side, margin)

        center_x = (self.bounds.MinX + self.bounds.MaxX) * 0.5
        center_y = (self.bounds.MinY + self.bounds.MaxY) * 0.5
        dim.X = center_x
        dim.Y = -center_y
        dim.StackIndex = 0
        return dim

    def _create_profile_ordinates(self, profile):
        datum = profile["datum"]
        margin = profile["perimeter"]

        self._create_ordinate_dim(datum, datum, axis=1, side=-1, margin=margin)
        self._create_ordinate_dim(datum, datum, axis=0, side=-1, margin=margin)

        for target in profile["Y_left"]:
            self._create_ordinate_dim(datum, target, axis=1, side=-1, margin=margin)
        for target in profile["Y_right"]:
            self._create_ordinate_dim(datum, target, axis=1, side=1, margin=margin)
        for target in profile["X_top"]:
            self._create_ordinate_dim(datum, target, axis=0, side=1, margin=margin)
        for target in profile["X_bottom"]:
            self._create_ordinate_dim(datum, target, axis=0, side=-1, margin=margin)

    def _collect_fixture_groups(self):
        center_x = (self.bounds.MinX + self.bounds.MaxX) * 0.5
        center_y = (self.bounds.MinY + self.bounds.MaxY) * 0.5
        groups = {}

        ordinate_dims = [
            obj
            for obj in self.document.Objects
            if obj.TypeId == "TechDraw::DrawViewOrdinateDimension"
        ]

        for order, dim in enumerate(ordinate_dims):
            axis = self._axis_index(dim)
            origin_obj, origin_name = self._unpack_link_sub(dim.OriginReference)
            target_obj, target_name = self._unpack_link_sub(dim.TargetReference)
            if origin_obj != self.view or target_obj != self.view:
                continue

            origin = self.vertex_map[origin_name]
            target = self.vertex_map[target_name]
            baseline = self._baseline_from_offset(axis, origin, dim.BaselineOffset)
            font_size = self._as_float(getattr(dim.ViewObject, "Fontsize", 5.0))

            if axis == 1:
                side = 1 if baseline >= center_x else -1
                edge = self.bounds.MaxX if side > 0 else self.bounds.MinX
                base = target.y
                resolved = -self._as_float(dim.Y)
                span = self.bounds.MaxY - self.bounds.MinY
            else:
                side = 1 if baseline >= center_y else -1
                edge = self.bounds.MaxY if side > 0 else self.bounds.MinY
                base = target.x
                resolved = self._as_float(dim.X)
                span = self.bounds.MaxX - self.bounds.MinX

            key = (axis, side, origin_name)
            groups.setdefault(key, []).append(
                {
                    "order": order,
                    "name": dim.Name,
                    "target": target_name,
                    "datum": origin_name == target_name,
                    "side": side,
                    "baseline": self._as_float(baseline),
                    "edge": self._as_float(edge),
                    "distance": abs(self._as_float(baseline) - self._as_float(edge)),
                    "base": self._as_float(base),
                    "resolved": self._as_float(resolved),
                    "span": self._as_float(span),
                    "font_size": self._as_float(font_size),
                }
            )

        return groups

    def _assert_common_layout_rules(self, groups):
        self.assertIn((1, -1, "Vertex1"), groups)
        self.assertIn((1, 1, "Vertex1"), groups)
        self.assertIn((0, -1, "Vertex1"), groups)
        self.assertEqual(len(groups[(1, -1, "Vertex1")]), 8)
        self.assertEqual(len(groups[(1, 1, "Vertex1")]), 2)
        self.assertEqual(len(groups[(0, -1, "Vertex1")]), 7)

        for key, entries in groups.items():
            entries.sort(key=lambda e: (e["base"], e["order"]))
            for idx in range(1, len(entries)):
                self.assertGreaterEqual(
                    entries[idx]["resolved"] + 1.0e-6,
                    entries[idx - 1]["resolved"],
                    msg="monotonic fail key={} prev={} curr={}".format(
                        key, entries[idx - 1], entries[idx]
                    ),
                )

            distances = [e["distance"] for e in entries]
            self.assertLessEqual(
                max(distances) - min(distances),
                1.0e-4,
                msg="baseline-distance mismatch key={} entries={}".format(key, entries),
            )

            for item in entries:
                if item["side"] > 0:
                    self.assertGreaterEqual(
                        item["baseline"] + 1.0e-6,
                        item["edge"],
                        msg="outside-side fail key={} item={}".format(key, item),
                    )
                else:
                    self.assertLessEqual(
                        item["baseline"] - 1.0e-6,
                        item["edge"],
                        msg="outside-side fail key={} item={}".format(key, item),
                    )

    def _assert_readable_spacing(self, groups):
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
        clearance = float(prefs.GetFloat("TextClearance", 3.0))

        for key, entries in groups.items():
            if len(entries) < 2:
                continue
            entries.sort(key=lambda e: (e["resolved"], e["order"]))
            for idx in range(1, len(entries)):
                prev = entries[idx - 1]
                curr = entries[idx]
                # Rendered across-leader footprint is roughly text height for both
                # horizontal Y-ordinate text and rotated X-ordinate text.
                required_gap = 0.5 * prev["font_size"] + 0.5 * curr["font_size"] + clearance
                actual_gap = curr["resolved"] - prev["resolved"]
                self.assertGreaterEqual(
                    actual_gap + 1.0e-6,
                    required_gap,
                    msg="readability gap fail key={} prev={} curr={} actual_gap={} required_gap={}".format(
                        key, prev, curr, actual_gap, required_gap
                    ),
                )

    def _run_autolayout(self, layout_mode):
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
        prefs.SetInt("LayoutMode", layout_mode)
        prefs.SetInt("FixedDirectionX", 0)  # Right (+X)
        prefs.SetInt("FixedDirectionY", 0)  # Up (+Y)
        prefs.SetFloat("TextClearance", 3.0)

        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(self.document.Name, self.view.Name)
        Gui.runCommand("TechDraw_OrdinateAutoLayout", 0)
        self.document.recompute()
        self._wait(500)

    def testStepperBracketDatumBiasedRules(self):
        self._run_autolayout(layout_mode=0)
        groups = self._collect_fixture_groups()
        self._assert_common_layout_rules(groups)
        self._assert_readable_spacing(groups)

        for entries in groups.values():
            for item in entries:
                if item["datum"]:
                    delta = item["resolved"] - item["base"]
                    self.assertAlmostEqual(delta, 0.0, delta=1.0e-4)

    def testStepperBracketFullSpanRules(self):
        self._run_autolayout(layout_mode=1)
        groups = self._collect_fixture_groups()
        self._assert_common_layout_rules(groups)
        self._assert_readable_spacing(groups)

        bottom_group = groups[(0, -1, "Vertex1")]
        resolved = [item["resolved"] for item in bottom_group]
        span = max(resolved) - min(resolved)
        available = bottom_group[0]["span"]
        self.assertGreaterEqual(span, available * 0.45)


class DrawViewOrdinateLeaderGeometryTest(unittest.TestCase):
    INCH = 25.4
    PART_WIDTH = 5.0 * INCH
    PART_HEIGHT = 3.0 * INCH
    LEFT_COLUMN_X = 0.90 * INCH
    LEFT_COLUMN_YS = [0.40 * INCH, 0.55 * INCH, 0.70 * INCH]
    ROW_XS = [2.10 * INCH, 2.30 * INCH, 2.50 * INCH, 2.70 * INCH]
    BOTTOM_ROW_Y = 0.45 * INCH
    TOP_ROW_Y = BOTTOM_ROW_Y + (2.0 * INCH)

    def setUp(self):
        self.doc_name = "TDOrdinateLeaderGeom_{}".format(uuid.uuid4().hex[:8])
        FreeCAD.newDocument(self.doc_name)
        FreeCAD.setActiveDocument(self.doc_name)
        FreeCAD.ActiveDocument = FreeCAD.getDocument(self.doc_name)
        self.document = FreeCAD.ActiveDocument

        self._build_test_part_with_centers()
        self.page = createPageWithSVGTemplate(self.document)
        self.page.Scale = 2.0

        self.view = self.document.addObject("TechDraw::DrawViewPart", "View")
        self.page.addView(self.view)
        self.view.Source = [self.document.Plate, self.document.Centers]
        self.view.Direction = FreeCAD.Vector(0, 0, 1)
        self.view.X = 120
        self.view.Y = 140
        self.document.recompute()
        self._wait(1200)

        self.vertex_map = self._collect_projected_vertices(self.view)
        self.bounds = self._compute_bounds(self.vertex_map)
        datum_x, datum_y = self._model_to_view(0.0, 0.0)
        self.datum = self._find_vertex_near(datum_x, datum_y, tol=0.60)
        self.assertTrue(self.datum.startswith("Vertex"))

    def tearDown(self):
        Gui.Selection.clearSelection()
        if hasattr(self, "doc_name") and self.doc_name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc_name)

    def _wait(self, milliseconds):
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        loop.exec_()

    def _build_test_part_with_centers(self):
        plate = Part.makeBox(self.PART_WIDTH, self.PART_HEIGHT, 6.0)
        center_pts = []
        center_pts.extend([(self.LEFT_COLUMN_X, y) for y in self.LEFT_COLUMN_YS])
        center_pts.extend([(x, self.TOP_ROW_Y) for x in self.ROW_XS])
        center_pts.extend([(x, self.BOTTOM_ROW_Y) for x in self.ROW_XS])
        for cx, cy in center_pts:
            hole = Part.makeCylinder(1.8, 6.0, FreeCAD.Vector(cx, cy, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0))
            plate = plate.cut(hole)

        edges = []
        half = 1.4
        for cx, cy in center_pts:
            center = FreeCAD.Vector(cx, cy, 0.0)
            edges.append(Part.makeLine(FreeCAD.Vector(cx - half, cy, 0.0), center))
            edges.append(Part.makeLine(center, FreeCAD.Vector(cx + half, cy, 0.0)))
            edges.append(Part.makeLine(FreeCAD.Vector(cx, cy - half, 0.0), center))
            edges.append(Part.makeLine(center, FreeCAD.Vector(cx, cy + half, 0.0)))
        markers = Part.Compound(edges)

        plate_obj = self.document.addObject("Part::Feature", "Plate")
        plate_obj.Shape = plate
        center_obj = self.document.addObject("Part::Feature", "Centers")
        center_obj.Shape = markers

    def _collect_projected_vertices(self, view):
        vertices = {}
        for idx in range(0, 700):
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
                vertices[key] = (name, FreeCAD.Vector(point.x, -point.y, point.z))
        return {name: point for name, point in vertices.values()}

    def _compute_bounds(self, vertex_map):
        xs = [p.x for p in vertex_map.values()]
        ys = [p.y for p in vertex_map.values()]

        class _Bounds:
            pass

        bounds = _Bounds()
        bounds.MinX = min(xs)
        bounds.MaxX = max(xs)
        bounds.MinY = min(ys)
        bounds.MaxY = max(ys)
        return bounds

    def _find_vertex_near(self, x, y, tol=0.60):
        best_name = ""
        best_dist = 1.0e9
        for name, point in self.vertex_map.items():
            dist = ((point.x - x) ** 2 + (point.y - y) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best_name = name
        self.assertLessEqual(best_dist, tol, msg="No vertex within tolerance near ({}, {})".format(x, y))
        return best_name

    def _model_to_view(self, x_model, y_model):
        return self.bounds.MinX + x_model, self.bounds.MaxY - y_model

    def _set_link_sub(self, dim, prop_name, view, sub_name):
        setattr(dim, prop_name, (view, [sub_name]))

    def _create_dim(self, origin_name, target_name, axis, baseline_side, across_shift, text_clear, color_rgb):
        dim_name = self.document.getUniqueObjectName("OrdinateDimension")
        dim = self.document.addObject("TechDraw::DrawViewOrdinateDimension", dim_name)
        self.page.addView(dim)
        self._set_link_sub(dim, "OriginReference", self.view, origin_name)
        self._set_link_sub(dim, "TargetReference", self.view, target_name)
        dim.Axis = "Y" if axis == 1 else "X"
        dim.MeasureType = "Projected"
        view_scale = self._as_float(getattr(self.view, "Scale", 1.0))
        if abs(view_scale) <= 1.0e-9:
            view_scale = 1.0

        origin = self.vertex_map[origin_name]
        target = self.vertex_map[target_name]
        perimeter_offset = 25.4
        if axis == 1:
            baseline = self.bounds.MaxX + perimeter_offset if baseline_side > 0 else self.bounds.MinX - perimeter_offset
            dim.BaselineOffset = baseline - origin.x
            dim.X = (baseline + baseline_side * text_clear) * view_scale
            dim.Y = -(target.y + across_shift) * view_scale
        else:
            baseline = self.bounds.MaxY + perimeter_offset if baseline_side > 0 else self.bounds.MinY - perimeter_offset
            dim.BaselineOffset = origin.y - baseline
            dim.X = (target.x + across_shift) * view_scale
            dim.Y = -(baseline + baseline_side * text_clear) * view_scale

        dim.StackIndex = 0 if abs(across_shift) < 1.0e-6 else 1
        dim.ViewObject.Color = color_rgb
        return dim

    def _axis_index(self, dim):
        axis = dim.Axis
        if isinstance(axis, int):
            return axis
        return 1 if str(axis).upper() == "Y" else 0

    def _unpack_link_sub_local(self, value):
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

    def _unpack_link_sub(self, value):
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

    def _unpack_link_sub(self, value):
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

    def _as_float(self, value):
        if hasattr(value, "Value"):
            return float(value.Value)
        return float(value)

    def _split_style(self, style):
        parsed = {}
        if not style:
            return parsed
        for chunk in style.split(";"):
            if ":" not in chunk:
                continue
            key, value = chunk.split(":", 1)
            parsed[key.strip()] = value.strip().lower()
        return parsed

    def _normalize_color(self, value):
        if not value:
            return ""
        value = value.strip().lower()
        if value.startswith("#"):
            if len(value) == 4:
                return "#" + "".join(ch * 2 for ch in value[1:])
            return value
        if value.startswith("rgb(") and value.endswith(")"):
            nums = [int(float(n.strip())) for n in value[4:-1].split(",")]
            if len(nums) == 3:
                return "#{:02x}{:02x}{:02x}".format(nums[0], nums[1], nums[2])
        return value

    def _parse_svg_path_subpaths(self, d_attr):
        token_re = re.compile(r"[MmLlZz]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
        tokens = token_re.findall(d_attr or "")
        idx = 0
        cmd = None
        cur_x = 0.0
        cur_y = 0.0
        start_x = 0.0
        start_y = 0.0
        paths = []
        current = []

        def add_point(x, y):
            if not current or abs(current[-1][0] - x) > 1.0e-9 or abs(current[-1][1] - y) > 1.0e-9:
                current.append((x, y))

        while idx < len(tokens):
            t = tokens[idx]
            if re.match(r"[MmLlZz]", t):
                cmd = t
                idx += 1
                if cmd in ("Z", "z"):
                    if current:
                        add_point(start_x, start_y)
                        paths.append(current[:])
                        current = []
                continue
            if cmd is None:
                break
            if cmd in ("M", "m", "L", "l"):
                if idx + 1 >= len(tokens):
                    break
                x = float(tokens[idx])
                y = float(tokens[idx + 1])
                idx += 2
                if cmd in ("m", "l"):
                    x += cur_x
                    y += cur_y
                if cmd in ("M", "m"):
                    if current:
                        paths.append(current[:])
                        current = []
                    start_x, start_y = x, y
                    add_point(x, y)
                    cmd = "L" if cmd == "M" else "l"
                else:
                    add_point(x, y)
                cur_x, cur_y = x, y
                continue
            idx += 1

        if current:
            paths.append(current[:])
        return paths

    def _find_stub_jog_polyline(self, subpaths, axis):
        tol_axis = 0.25
        tol_len = 0.20
        best = None
        best_len = -1.0
        for points in subpaths:
            if len(points) < 4:
                continue
            segments = []
            for i in range(1, len(points)):
                x0, y0 = points[i - 1]
                x1, y1 = points[i]
                dx = x1 - x0
                dy = y1 - y0
                length = (dx * dx + dy * dy) ** 0.5
                if length <= tol_len:
                    continue
                segments.append((dx, dy, length))
            if len(segments) < 3:
                continue

            first = segments[0]
            last = segments[-1]
            if axis == 1:
                first_axis = abs(first[1]) <= tol_axis and abs(first[0]) > tol_len
                last_axis = abs(last[1]) <= tol_axis and abs(last[0]) > tol_len
                cross_axis_segment = any(
                    abs(seg[0]) <= tol_axis and abs(seg[1]) > tol_len for seg in segments[1:-1]
                )
            else:
                first_axis = abs(first[0]) <= tol_axis and abs(first[1]) > tol_len
                last_axis = abs(last[0]) <= tol_axis and abs(last[1]) > tol_len
                cross_axis_segment = any(
                    abs(seg[1]) <= tol_axis and abs(seg[0]) > tol_len for seg in segments[1:-1]
                )
            angled_segment = any(
                abs(seg[0]) > tol_len and abs(seg[1]) > tol_len for seg in segments[1:-1]
            )
            if not (first_axis and last_axis and (cross_axis_segment or angled_segment)):
                continue

            total = sum(seg[2] for seg in segments)
            if total > best_len:
                best_len = total
                best = {"segments": segments, "points": points}
        return best

    def testJoggedLeadersHaveStubsAndAngledJoin(self):
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Ordinate")
        prefs.SetFloat("JogStubLength", 4.0)
        prefs.SetBool("JogStubUsePercent", False)
        prefs.SetFloat("TextClearance", 2.0)

        left_a = self._find_vertex_near(*self._model_to_view(self.LEFT_COLUMN_X, self.LEFT_COLUMN_YS[1]))
        left_b = self._find_vertex_near(*self._model_to_view(self.LEFT_COLUMN_X, self.LEFT_COLUMN_YS[2]))
        top_a = self._find_vertex_near(*self._model_to_view(self.ROW_XS[1], self.TOP_ROW_Y))
        top_b = self._find_vertex_near(*self._model_to_view(self.ROW_XS[2], self.TOP_ROW_Y))
        bot_a = self._find_vertex_near(*self._model_to_view(self.ROW_XS[0], self.BOTTOM_ROW_Y))

        dims = []
        # Base dimensions first: Y and X datums from lower-left origin.
        dims.append(self._create_dim(self.datum, self.datum, axis=1, baseline_side=-1,
                                     across_shift=0.0, text_clear=12.0, color_rgb=(1.0, 0.0, 0.0)))
        dims.append(self._create_dim(self.datum, self.datum, axis=0, baseline_side=-1,
                                     across_shift=0.0, text_clear=12.0, color_rgb=(0.0, 0.0, 1.0)))

        dims.append(self._create_dim(self.datum, left_a, axis=1, baseline_side=-1,
                                     across_shift=0.0, text_clear=12.0, color_rgb=(1.0, 0.5, 0.0)))
        dims.append(self._create_dim(self.datum, left_b, axis=1, baseline_side=-1,
                                     across_shift=6.0, text_clear=12.0, color_rgb=(0.0, 1.0, 0.0)))

        dims.append(self._create_dim(self.datum, top_a, axis=0, baseline_side=1,
                                     across_shift=0.0, text_clear=12.0, color_rgb=(0.4, 0.4, 1.0)))
        dims.append(self._create_dim(self.datum, top_b, axis=0, baseline_side=1,
                                     across_shift=6.0, text_clear=12.0, color_rgb=(0.0, 1.0, 1.0)))
        dims.append(self._create_dim(self.datum, bot_a, axis=0, baseline_side=-1,
                                     across_shift=0.0, text_clear=12.0, color_rgb=(0.8, 0.0, 1.0)))

        self.document.recompute()
        self._wait(600)

        # Verify the 1-inch perimeter rule on all generated dims.
        for dim in dims:
            axis = self._axis_index(dim)
            origin = self.vertex_map[self.datum]
            if axis == 1:
                baseline = origin.x + float(dim.BaselineOffset)
                edge = self.bounds.MinX if baseline < (self.bounds.MinX + self.bounds.MaxX) * 0.5 else self.bounds.MaxX
            else:
                baseline = origin.y - float(dim.BaselineOffset)
                edge = self.bounds.MinY if baseline < (self.bounds.MinY + self.bounds.MaxY) * 0.5 else self.bounds.MaxY
            self.assertAlmostEqual(abs(baseline - edge), 25.4, delta=1.0e-4)

        import TechDrawGui

        with tempfile.NamedTemporaryFile(prefix="td-ordinate-leader-", suffix=".svg", delete=False) as fh:
            svg_path = fh.name
        TechDrawGui.exportPageAsSvg(self.page, svg_path)

        tree = ET.parse(svg_path)
        root = tree.getroot()
        color_to_paths = {}
        def walk(elem, inherited_stroke=""):
            style = self._split_style(elem.attrib.get("style", ""))
            stroke = self._normalize_color(
                elem.attrib.get("stroke", "") or style.get("stroke", "") or inherited_stroke
            )
            if elem.tag.endswith("path"):
                subpaths = self._parse_svg_path_subpaths(elem.attrib.get("d", ""))
                if subpaths and stroke:
                    color_to_paths.setdefault(stroke, []).extend(subpaths)
            for child in list(elem):
                walk(child, stroke)

        walk(root, "")

        # Jogged dimensions must render start stub + angled segment + end stub.
        jog_targets = [
            ("#00ff00", 1),  # green horizontal jogged dim
            ("#00ffff", 0),  # cyan vertical jogged dim
        ]
        for color, axis in jog_targets:
            self.assertIn(color, color_to_paths, msg="Missing color {} in exported SVG".format(color))
            polyline = self._find_stub_jog_polyline(color_to_paths[color], axis)
            self.assertIsNotNone(
                polyline,
                msg="No stub+jog polyline found for color={} axis={}".format(color, axis),
            )
            first_len = polyline["segments"][0][2]
            last_len = polyline["segments"][-1][2]
            self.assertGreaterEqual(first_len, 2.0)
            self.assertGreaterEqual(last_len, 2.0)
            self.assertAlmostEqual(first_len, last_len, delta=1.5)


class DrawViewOrdinateMoveOriginMatrixTest(unittest.TestCase):
    INCH = 25.4
    PART_WIDTH = 5.0 * INCH
    PART_HEIGHT = 3.0 * INCH
    BIG_HOLE_CENTER = (2.95 * INCH, 1.50 * INCH)
    BIG_HOLE_RADIUS = 0.55 * INCH

    def setUp(self):
        self._doc_names = []

    def tearDown(self):
        Gui.Selection.clearSelection()
        for name in self._doc_names:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def _wait(self, milliseconds):
        loop = QtCore.QEventLoop()
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        loop.exec_()

    def _collect_projected_vertices(self, view):
        vertices = {}
        for idx in range(0, 1200):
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
                vertices[key] = (name, FreeCAD.Vector(point.x, -point.y, point.z))
        return {name: point for name, point in vertices.values()}

    def _compute_bounds(self, vertex_map):
        xs = [p.x for p in vertex_map.values()]
        ys = [p.y for p in vertex_map.values()]

        class _Bounds:
            pass

        bounds = _Bounds()
        bounds.MinX = min(xs)
        bounds.MaxX = max(xs)
        bounds.MinY = min(ys)
        bounds.MaxY = max(ys)
        return bounds

    def _model_to_view(self, bounds, x_model, y_model):
        return bounds.MinX + x_model, bounds.MaxY - y_model

    def _find_vertex_near(self, vertex_map, x, y, tol=0.70):
        best_name = ""
        best_dist = 1.0e9
        for name, point in vertex_map.items():
            dist = ((point.x - x) ** 2 + (point.y - y) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best_name = name
        self.assertLessEqual(best_dist, tol, msg="No vertex within tolerance near ({}, {})".format(x, y))
        return best_name

    def _set_link_sub(self, dim, prop_name, view, sub_name):
        setattr(dim, prop_name, (view, [sub_name]))

    def _axis_index(self, dim):
        axis = dim.Axis
        if isinstance(axis, int):
            return axis
        return 1 if str(axis).upper() == "Y" else 0

    def _unpack_link_sub_local(self, value):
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

    def _create_ordinate_dim(self, doc, page, view, vertex_map, bounds, origin_name, target_name, axis, side):
        dim_name = doc.getUniqueObjectName("OrdinateDimension")
        dim = doc.addObject("TechDraw::DrawViewOrdinateDimension", dim_name)
        page.addView(dim)
        self._set_link_sub(dim, "OriginReference", view, origin_name)
        self._set_link_sub(dim, "TargetReference", view, target_name)
        dim.Axis = "Y" if axis == 1 else "X"
        dim.MeasureType = "Projected"
        origin = vertex_map[origin_name]
        target = vertex_map[target_name]
        perimeter_offset = 25.4
        text_clear = 12.0

        if axis == 1:
            baseline = bounds.MaxX + perimeter_offset if side > 0 else bounds.MinX - perimeter_offset
            dim.BaselineOffset = baseline - origin.x
            dim.X = baseline + side * text_clear
            dim.Y = -target.y
        else:
            baseline = bounds.MaxY + perimeter_offset if side > 0 else bounds.MinY - perimeter_offset
            dim.BaselineOffset = origin.y - baseline
            dim.X = target.x
            dim.Y = -(baseline + side * text_clear)

        dim.StackIndex = 0
        return dim

    def _build_corner_doc(self, tag):
        doc_name = "TDOrdinateMoveMatrix_{}_{}".format(tag, uuid.uuid4().hex[:6])
        self._doc_names.append(doc_name)
        FreeCAD.newDocument(doc_name)
        FreeCAD.setActiveDocument(doc_name)
        doc = FreeCAD.getDocument(doc_name)
        doc.Label = doc_name

        plate = Part.makeBox(self.PART_WIDTH, self.PART_HEIGHT, 6.0)
        big_center = FreeCAD.Vector(self.BIG_HOLE_CENTER[0], self.BIG_HOLE_CENTER[1], 0.0)
        plate = plate.cut(
            Part.makeCylinder(
                self.BIG_HOLE_RADIUS,
                6.0,
                big_center,
                FreeCAD.Vector(0.0, 0.0, 1.0),
            )
        )

        small_holes = [
            (0.90 * self.INCH, 0.60 * self.INCH),
            (3.90 * self.INCH, 0.60 * self.INCH),
            (0.90 * self.INCH, 2.40 * self.INCH),
            (3.90 * self.INCH, 2.40 * self.INCH),
        ]
        for cx, cy in small_holes:
            plate = plate.cut(
                Part.makeCylinder(
                    0.12 * self.INCH,
                    6.0,
                    FreeCAD.Vector(cx, cy, 0.0),
                    FreeCAD.Vector(0.0, 0.0, 1.0),
                )
            )

        half = 1.4
        markers = Part.Compound(
            [
                Part.makeLine(FreeCAD.Vector(big_center.x - half, big_center.y, 0.0), big_center),
                Part.makeLine(big_center, FreeCAD.Vector(big_center.x + half, big_center.y, 0.0)),
                Part.makeLine(FreeCAD.Vector(big_center.x, big_center.y - half, 0.0), big_center),
                Part.makeLine(big_center, FreeCAD.Vector(big_center.x, big_center.y + half, 0.0)),
            ]
        )

        plate_obj = doc.addObject("Part::Feature", "Plate")
        plate_obj.Shape = plate
        marker_obj = doc.addObject("Part::Feature", "Centers")
        marker_obj.Shape = markers

        page = createPageWithSVGTemplate(doc)
        page.Scale = 1.0
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [plate_obj, marker_obj]
        view.Direction = FreeCAD.Vector(0.0, 0.0, 1.0)
        view.Scale = 1.0
        view.X = 120
        view.Y = 140
        doc.recompute()
        self._wait(600)

        vertex_map = self._collect_projected_vertices(view)
        if len(vertex_map) < 8:
            doc.recompute()
            self._wait(600)
            vertex_map = self._collect_projected_vertices(view)
        self.assertGreaterEqual(len(vertex_map), 8)
        bounds = self._compute_bounds(vertex_map)
        return doc, page, view, vertex_map, bounds

    def _resolve_vertex_point(self, view, sub_name):
        vertex = view.getVertexBySelection(sub_name)
        if not vertex:
            return None
        return FreeCAD.Vector(vertex.Point.x, -vertex.Point.y, vertex.Point.z)

    def _collect_origin_datums(self, doc, view, origin_point):
        axes = set()
        dims = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewOrdinateDimension"]
        for dim in dims:
            origin_obj, origin_sub = self._unpack_link_sub_local(dim.OriginReference)
            target_obj, target_sub = self._unpack_link_sub_local(dim.TargetReference)
            if origin_obj != view or target_obj != view:
                continue
            if not origin_sub or not target_sub:
                continue
            origin_pt = self._resolve_vertex_point(view, origin_sub)
            target_pt = self._resolve_vertex_point(view, target_sub)
            if origin_pt is None or target_pt is None:
                continue
            if (origin_pt - origin_point).Length <= 1.0e-4 and (target_pt - origin_point).Length <= 1.0e-4:
                axes.add(self._axis_index(dim))
        return axes

    def _collect_origin_datum_dims(self, doc, view, origin_point):
        result = []
        dims = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewOrdinateDimension"]
        for dim in dims:
            origin_obj, origin_sub = self._unpack_link_sub_local(dim.OriginReference)
            target_obj, target_sub = self._unpack_link_sub_local(dim.TargetReference)
            if origin_obj != view or target_obj != view:
                continue
            if not origin_sub or not target_sub:
                continue
            origin_pt = self._resolve_vertex_point(view, origin_sub)
            target_pt = self._resolve_vertex_point(view, target_sub)
            if origin_pt is None or target_pt is None:
                continue
            if (origin_pt - origin_point).Length > 1.0e-4:
                continue
            if (target_pt - origin_point).Length > 1.0e-4:
                continue
            result.append(dim)
        return result

    def _baseline_side(self, dim, origin_point, bounds):
        axis = self._axis_index(dim)
        if axis == 1:
            baseline = float(origin_point.x) + float(dim.BaselineOffset)
            center = 0.5 * (bounds.MinX + bounds.MaxX)
        else:
            baseline = float(origin_point.y) - float(dim.BaselineOffset)
            center = 0.5 * (bounds.MinY + bounds.MaxY)
        return 1 if baseline >= center else -1

    def _run_corner_scenario(self, corner_key, create_full_datum_pair=True):
        doc, page, view, vertex_map, bounds = self._build_corner_doc(corner_key)

        corner_models = {
            "ll": (0.0, 0.0),
            "lr": (self.PART_WIDTH, 0.0),
            "ul": (0.0, self.PART_HEIGHT),
            "ur": (self.PART_WIDTH, self.PART_HEIGHT),
        }
        side_map = {
            "ll": {"y_axis_side": -1, "x_axis_side": -1},
            "lr": {"y_axis_side": 1, "x_axis_side": -1},
            "ul": {"y_axis_side": -1, "x_axis_side": 1},
            "ur": {"y_axis_side": 1, "x_axis_side": 1},
        }
        datum_model = corner_models[corner_key]
        datum_name = self._find_vertex_near(vertex_map, *self._model_to_view(bounds, datum_model[0], datum_model[1]))
        center_name = self._find_vertex_near(
            vertex_map, *self._model_to_view(bounds, self.BIG_HOLE_CENTER[0], self.BIG_HOLE_CENTER[1]), tol=0.90
        )
        target_models = [
            (0.90 * self.INCH, 0.60 * self.INCH),
            (3.90 * self.INCH, 0.60 * self.INCH),
            (0.90 * self.INCH, 2.40 * self.INCH),
            (3.90 * self.INCH, 2.40 * self.INCH),
        ]
        target_names = [
            self._find_vertex_near(vertex_map, *self._model_to_view(bounds, x, y)) for x, y in target_models
        ]

        dims = []
        sides = side_map[corner_key]
        if create_full_datum_pair:
            dims.append(self._create_ordinate_dim(
                doc, page, view, vertex_map, bounds, datum_name, datum_name, axis=1, side=sides["y_axis_side"]))
            dims.append(self._create_ordinate_dim(
                doc, page, view, vertex_map, bounds, datum_name, datum_name, axis=0, side=sides["x_axis_side"]))
        else:
            dims.append(self._create_ordinate_dim(
                doc, page, view, vertex_map, bounds, datum_name, datum_name, axis=1, side=sides["y_axis_side"]))

        for target_name in target_names:
            dims.append(self._create_ordinate_dim(
                doc, page, view, vertex_map, bounds, datum_name, target_name, axis=1, side=sides["y_axis_side"]))
            dims.append(self._create_ordinate_dim(
                doc, page, view, vertex_map, bounds, datum_name, target_name, axis=0, side=sides["x_axis_side"]))

        doc.recompute()
        self._wait(300)

        before_layout = {
            dim.Name: {
                "axis": self._axis_index(dim),
                "x": float(dim.X),
                "y": float(dim.Y),
                "stack": int(dim.StackIndex),
            }
            for dim in dims
        }
        seed_dim = dims[0]

        Gui.activateWorkbench("TechDrawWorkbench")
        self._wait(80)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, seed_dim.Name)
        Gui.Selection.addSelection(doc.Name, view.Name, center_name)
        self._wait(120)
        Gui.runCommand("TechDraw_OrdinateMoveOrigin", 0)
        self._wait(250)
        doc.recompute()
        self._wait(400)

        for dim in dims:
            before = before_layout[dim.Name]
            # Moving the datum origin must not move leader geometry.
            # Preserve across placement and stack; only value text may change.
            if before["axis"] == 1:
                self.assertAlmostEqual(float(dim.Y), before["y"], delta=1.0e-4)
            else:
                self.assertAlmostEqual(float(dim.X), before["x"], delta=1.0e-4)
            self.assertEqual(int(dim.StackIndex), before["stack"])

        center_point = vertex_map[center_name]
        moved_datum_dims = self._collect_origin_datum_dims(doc, view, center_point)
        datum_axes = self._collect_origin_datums(doc, view, center_point)
        self.assertIn(0, datum_axes, msg="Missing X-axis datum at moved origin for corner {}".format(corner_key))
        self.assertIn(1, datum_axes, msg="Missing Y-axis datum at moved origin for corner {}".format(corner_key))
        self.assertEqual(
            1,
            sum(1 for dim in moved_datum_dims if self._axis_index(dim) == 0),
            msg="Unexpected count of X-axis datum dims at moved origin for corner {}".format(corner_key),
        )
        self.assertEqual(
            1,
            sum(1 for dim in moved_datum_dims if self._axis_index(dim) == 1),
            msg="Unexpected count of Y-axis datum dims at moved origin for corner {}".format(corner_key),
        )

        if not create_full_datum_pair:
            expected = side_map[corner_key]
            for dim in moved_datum_dims:
                axis = self._axis_index(dim)
                side = self._baseline_side(dim, center_point, bounds)
                if axis == 1:
                    self.assertEqual(
                        expected["y_axis_side"],
                        side,
                        msg="Created Y-axis datum side mismatch for corner {}".format(corner_key),
                    )
                else:
                    self.assertEqual(
                        expected["x_axis_side"],
                        side,
                        msg="Created X-axis datum side mismatch for corner {}".format(corner_key),
                    )

    def testMoveOriginCornerMatrixPreservesPlacementAndDatumPair(self):
        for corner in ("ll", "lr", "ul", "ur"):
            with self.subTest(corner=corner):
                self._run_corner_scenario(corner, create_full_datum_pair=True)

    def testMoveOriginCreatesMissingDatumMate(self):
        self._run_corner_scenario("ll", create_full_datum_pair=False)


if __name__ == "__main__":
    unittest.main()
