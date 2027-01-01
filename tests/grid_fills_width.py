"""Drawn squares only: grid columns share the panel's width."""
import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
import lang, ui_theme as ui
ui.save_setting = lambda k, v: None; ui.load_settings = lambda: {}
from PySide6.QtWidgets import QApplication, QListWidgetItem, QListWidget
from PySide6.QtGui import QPixmap, QIcon, QColor
from PySide6.QtCore import Qt, QSize
from PySide6.QtTest import QTest
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
def make(kind, n=60):
    if kind == "photos": g = ui.PhotoGrid()
    else:
        g = ui.HintList(); g.setViewMode(QListWidget.ViewMode.IconMode); g.setResizeMode(QListWidget.ResizeMode.Adjust); g.setMovement(QListWidget.Movement.Static)
    g.setIconSize(QSize(96, 96)); g.setGridSize(QSize(124, 150))
    pm = QPixmap(96, 96); pm.fill(QColor("#888"))
    for i in range(n): g.addItem(QListWidgetItem(QIcon(pm), f"p {i}"))
    return g
def look(g, w):
    g.resize(w, 500); g.show(); app.processEvents(); QTest.qWait(120)
    vp = g.viewport().width(); rects = [g.visualItemRect(g.item(i)) for i in range(g.count())]
    top = rects[0].top(); row = [r for r in rects if r.top() == top]; cols = len(row)
    left, right = min(r.left() for r in row), max(r.right() for r in row)
    return vp, cols, left, vp - 1 - right, g.horizontalScrollBar().maximum()
for kind in ("photos", "faces"):
    g = make(kind)
    for w in (180, 270, 300, 420, 640, 905):
        vp, cols, l, r, hbar = look(g, w)
        print(f"{lang.current} {kind} width {w}: {cols} column(s) | cell {g.gridSize().width()} | empty strip left/right: {l}/{r} px | no sideways scroll: {hbar == 0}")
    g.setGridSize(QSize(200, 240)); vp, cols, l, r, hbar = look(g, 905); print(f"   bigger size from the slider: {cols} columns, strips {l}/{r}, cell kept at least as asked: {g.gridSize().width() >= 200}")
    g.close()
g = make("photos", 1); vp, cols, l, r, hbar = look(g, 640); print("one photo alone: not stretched across the panel:", g.gridSize().width() < 200, "| strips", l, r); g.close()
g = make("photos", 3000); import time; t = time.time(); [ (g.resize(w, 500), app.processEvents()) for w in range(400, 900, 10) ] if (g.show() or True) else 0; print("3000 photos, 50 widths: %.2f s" % (time.time() - t)); g.close()
print("closed")
