import os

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
                resolved = self._as_float(-dim.Y)
                span = self._as_float(self.bounds.MaxY - self.bounds.MinY)
            else:
                side = 1 if baseline >= center_y else -1
                edge = self._as_float(self.bounds.MaxY if side > 0 else self.bounds.MinY)
                across = self._as_float(target.x)
                resolved = self._as_float(dim.X)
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
                    self.assertAlmostEqual(delta, 0.0, delta=1.0e-4)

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


if __name__ == "__main__":
    unittest.main()
