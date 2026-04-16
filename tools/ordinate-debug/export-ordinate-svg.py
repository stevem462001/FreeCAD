#!/usr/bin/env python3
"""
Export the generated ordinate regression page as SVG from FreeCAD GUI.
"""

import os
import sys

import FreeCAD
import FreeCADGui as Gui
import TechDrawGui
from PySide import QtCore


def _wait_ms(ms):
    loop = QtCore.QEventLoop()
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    loop.exec_()


def main():
    repo_root = os.getcwd()
    in_path = os.environ.get(
        "TD_ORDINATE_SCORE_FILE",
        os.path.join(repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression.FCStd"),
    )
    out_path = os.environ.get(
        "TD_ORDINATE_SVG_FILE",
        os.path.join(repo_root, "tools", "ordinate-debug", "results", "OrdinatePlacementRegression.svg"),
    )
    if not os.path.exists(in_path):
        print("ERROR: fixture not found:", in_path)
        return 2

    doc = FreeCAD.openDocument(in_path)
    FreeCAD.setActiveDocument(doc.Name)
    doc.recompute()
    _wait_ms(1200)

    pages = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"]
    if not pages:
        print("ERROR: no DrawPage found")
        return 2
    page = pages[0]
    TechDrawGui.exportPageAsSvg(page, out_path)
    print("Exported:", out_path)

    FreeCAD.closeDocument(doc.Name)
    main_window = Gui.getMainWindow()
    if main_window:
        main_window.close()
    return 0


exit_code = main()
if exit_code:
    sys.exit(exit_code)
