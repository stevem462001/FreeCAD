#!/usr/bin/env python3
"""
Inline regression preview for ordinate placement.

This script runs under FreeCAD GUI, opens the regression FCStd, minimizes
test/unit windows, fits the TechDraw page to the view, pauses briefly, and
then closes FreeCAD so the regression script can continue.
"""

import os
import sys

import FreeCAD
import FreeCADGui as Gui
from PySide import QtCore
from PySide import QtGui

_saved_color_prefs = None


def _set_color_preview_prefs():
    global _saved_color_prefs
    groups = [
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors"),
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences//Mod/TechDraw/Colors"),
    ]
    _saved_color_prefs = []
    for grp in groups:
        prev_mono = grp.GetBool("Monochrome", False)
        _saved_color_prefs.append((grp, prev_mono))
        grp.SetBool("Monochrome", False)


def _restore_color_preview_prefs():
    global _saved_color_prefs
    if not _saved_color_prefs:
        return
    for grp, mono in _saved_color_prefs:
        grp.SetBool("Monochrome", bool(mono))
    _saved_color_prefs = None


def _find_page(doc):
    for obj in doc.Objects:
        if obj.TypeId == "TechDraw::DrawPage":
            return obj
    return None


def _activate_page_view(doc, page):
    # Best-effort: open the page in TechDraw and fit to window.
    try:
        Gui.activateWorkbench("TechDrawWorkbench")
    except Exception:
        pass

    try:
        vp = Gui.ActiveDocument.getObject(page.Name)
        if vp and hasattr(vp, "doubleClicked"):
            vp.doubleClicked()
    except Exception:
        pass

    try:
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, page.Name)
    except Exception:
        pass

    try:
        Gui.runCommand("Std_ViewFitAll", 0)
    except Exception:
        pass

    # Slight zoom-out after fit so user can capture full context quickly.
    zoom_steps = int(os.environ.get("TD_ORDINATE_PREVIEW_ZOOMOUT", "2"))
    if zoom_steps < 0:
        zoom_steps = 0
    for _ in range(zoom_steps):
        zoomed = False
        for cmd in ("Std_ZoomOut", "Std_ViewZoomOut"):
            try:
                Gui.runCommand(cmd, 0)
                zoomed = True
                break
            except Exception:
                continue
        if not zoomed:
            break


def _style_expected_overlay(doc):
    overlay = doc.getObject("ExpectedOverlay")
    if not overlay or not overlay.ViewObject:
        return
    vo = overlay.ViewObject
    try:
        modes = []
        if hasattr(vo, "listDisplayModes"):
            modes = list(vo.listDisplayModes())
        if "Flat Lines" in modes:
            vo.DisplayMode = "Flat Lines"
        elif "Shaded" in modes:
            vo.DisplayMode = "Shaded"
    except Exception:
        pass
    if hasattr(vo, "FaceColor"):
        vo.FaceColor = (0.2, 1.0, 0.2)
    if hasattr(vo, "FaceTransparency"):
        vo.FaceTransparency = 35
    if hasattr(vo, "LineWidth"):
        vo.LineWidth = 1.4
    if hasattr(vo, "ShowAllEdges"):
        vo.ShowAllEdges = True
    if hasattr(vo, "SectionLineColor"):
        vo.SectionLineColor = (0.0, 0.75, 0.0)
    if hasattr(vo, "StackOrder"):
        vo.StackOrder = 100


def _style_expected_cosmetic_boxes(doc):
    view = doc.getObject("View")
    if not view:
        return
    try:
        for ce in list(view.CosmeticEdges):
            fmt = dict(ce.Format)
            fmt["style"] = 0
            fmt["weight"] = 0.7
            fmt["color"] = (0.0, 1.0, 0.0, 1.0)
            fmt["visible"] = True
            ce.Format = fmt
    except Exception:
        pass


def _minimize_test_windows(main_window):
    for widget in QtGui.QApplication.topLevelWidgets():
        if widget is None or widget == main_window:
            continue
        title = widget.windowTitle() or ""
        lower = title.lower()
        if "test" in lower or "unit" in lower:
            try:
                widget.showMinimized()
            except Exception:
                pass


def _close_app(doc_name):
    _restore_color_preview_prefs()
    try:
        if doc_name and doc_name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(doc_name)
    except Exception:
        pass
    main_window = Gui.getMainWindow()
    if main_window:
        main_window.close()


def main():
    target_path = os.environ.get("TD_ORDINATE_PREVIEW_FILE", "")
    if not target_path:
        repo_root = os.getcwd()
        target_path = os.path.join(
            repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression.FCStd"
        )
    if not os.path.exists(target_path):
        print("[inline-preview] Missing file:", target_path)
        return 1

    pause_ms = int(float(os.environ.get("TD_ORDINATE_PREVIEW_PAUSE", "5")) * 1000.0)
    if pause_ms < 500:
        pause_ms = 500

    doc = FreeCAD.openDocument(target_path)
    FreeCAD.setActiveDocument(doc.Name)
    _set_color_preview_prefs()

    def do_preview():
        main_window = Gui.getMainWindow()
        _minimize_test_windows(main_window)
        _style_expected_overlay(doc)
        _style_expected_cosmetic_boxes(doc)
        doc.recompute()
        page = _find_page(doc)
        if page:
            _activate_page_view(doc, page)
        QtCore.QTimer.singleShot(pause_ms, lambda: _close_app(doc.Name))

    QtCore.QTimer.singleShot(500, do_preview)
    print("[inline-preview] Opened and showing page:", target_path)
    print("[inline-preview] Pause seconds:", pause_ms / 1000.0)
    return 0


exit_code = main()
if exit_code:
    sys.exit(exit_code)
