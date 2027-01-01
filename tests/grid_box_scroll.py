"""Drawn squares only: a selection box dragged past the edge scrolls the grid."""
import sys, os, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
import lang, ui_theme as ui
ui.save_setting = lambda k, v: None; ui.load_settings = lambda: {}
from PySide6.QtWidgets import QApplication, QListWidgetItem
from PySide6.QtGui import QPixmap, QIcon, QColor, QMouseEvent
from PySide6.QtCore import Qt, QSize, QPoint, QPointF, QEvent
from PySide6.QtTest import QTest
app = QApplication([]); ui.apply_theme(app, "light")
opened = []
def grid(drag=False):
    g = ui.PhotoGrid(); g._open = lambda *a: opened.append(1)
    g.setIconSize(QSize(100, 100)); g.setGridSize(QSize(120, 130)); g.resize(640, 420)
    pm = QPixmap(100, 100); pm.fill(QColor("#888"))
    for i in range(400):
        it = QListWidgetItem(QIcon(pm), str(i)); it.setData(Qt.ItemDataRole.UserRole, f"X:/none/{i}.jpg"); g.addItem(it)
    if drag: g.enable_drag()
    g.show(); app.processEvents(); QTest.qWait(150); return g
def ev(g, kind, pos, button, buttons):
    QApplication.sendEvent(g.viewport(), QMouseEvent(kind, QPointF(pos), QPointF(g.viewport().mapToGlobal(pos)), button, buttons, Qt.KeyboardModifier.NoModifier))
L, N = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
g = grid(); bar = g.verticalScrollBar(); vp = g.viewport(); gap = QPoint(vp.width() - 6, 60)  # the empty strip beside the last column
print("double click opens from the start (was lost until a drag):", g.receivers("2itemDoubleClicked(QListWidgetItem*)") > 0)
ev(g, QEvent.Type.MouseButtonPress, gap, L, L); ev(g, QEvent.Type.MouseMove, QPoint(40, 200), N, L); app.processEvents()
inside = len(g.selectedItems()); print("box inside the grid: selects", inside, "| no scroll:", bar.value() == 0, "| timer off:", not g._band_timer.isActive())
ev(g, QEvent.Type.MouseMove, QPoint(40, vp.height() + 40), N, L); QTest.qWait(500)
down, sel_down = bar.value(), len(g.selectedItems()); print("held below the edge 0.5 s: scrolled to", down, "| selected now", sel_down, "| more than before:", sel_down > inside)
ev(g, QEvent.Type.MouseMove, QPoint(40, vp.height() + 300), N, L); QTest.qWait(500); far = bar.value() - down; print("held farther out: faster:", far > down, f"({far} vs {down})", "| first speed as meant (about 480 px in 0.5 s):", 300 < down < 650)
ev(g, QEvent.Type.MouseMove, QPoint(40, 200), N, L); v = bar.value(); QTest.qWait(250); print("mouse back inside: scrolling stops:", bar.value() == v)
ev(g, QEvent.Type.MouseMove, QPoint(40, -60), N, L); QTest.qWait(400); print("held above the edge: scrolls back up:", bar.value() < v)
ev(g, QEvent.Type.MouseMove, QPoint(40, -4000), N, L); QTest.qWait(1500); print("up to the very top and stays there:", bar.value() == 0, "| selection shrank back to", len(g.selectedItems()))
ev(g, QEvent.Type.MouseMove, QPoint(40, vp.height() + 50), N, L); QTest.qWait(200); ev(g, QEvent.Type.MouseButtonRelease, QPoint(40, vp.height() + 50), L, N); v = bar.value(); kept = len(g.selectedItems()); QTest.qWait(250)
print("released: scrolling stops:", bar.value() == v and not g._band_timer.isActive(), "| Qt edge scrolling back on:", g.hasAutoScroll(), "| selection kept:", len(g.selectedItems()) == kept and kept > 0)
ev(g, QEvent.Type.MouseButtonPress, gap, Qt.MouseButton.RightButton, Qt.MouseButton.RightButton); ev(g, QEvent.Type.MouseMove, QPoint(40, vp.height() + 80), N, Qt.MouseButton.RightButton); QTest.qWait(200); print("right button held past the edge: no scroll:", bar.value() == v)
ev(g, QEvent.Type.MouseButtonRelease, gap, Qt.MouseButton.RightButton, N)
ev(g, QEvent.Type.MouseButtonPress, gap, L, L); ev(g, QEvent.Type.MouseMove, QPoint(40, vp.height() + 80), N, L); g.hide(); v = bar.value(); QTest.qWait(200); print("grid hidden in the middle of a box: stops:", bar.value() == v and not g._band_timer.isActive())
# width: the old stretching trouble - a box dragged past the side edge must not widen or scroll sideways
g2 = grid(); vp2 = g2.viewport(); ev(g2, QEvent.Type.MouseButtonPress, QPoint(vp2.width() - 6, 60), L, L); ev(g2, QEvent.Type.MouseMove, QPoint(-500, vp2.height() + 60), N, L); QTest.qWait(400)
print("dragged past the side and the bottom: no sideways scroll:", g2.horizontalScrollBar().value() == 0 and g2.horizontalScrollBar().maximum() == 0, "| columns unchanged:", g2.visualItemRect(g2.item(5)).top() > g2.visualItemRect(g2.item(0)).top() or g2.visualItemRect(g2.item(4)).left() > 0)
ev(g2, QEvent.Type.MouseButtonRelease, QPoint(0, 0), L, N)
# photos that can be dragged out: carrying selected ones does not scroll as a box
g3 = grid(drag=True); g3.item(0).setSelected(True); c = g3.visualItemRect(g3.item(0)).center(); QApplication.sendEvent(g3.viewport(), QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(c), QPointF(g3.viewport().mapToGlobal(c)), L, L, Qt.KeyboardModifier.NoModifier))
print("press on a selected photo that can be carried: not a box:", g3._band is None)
ev(g3, QEvent.Type.MouseButtonRelease, c, L, N)
g4 = grid(); g4.setFocus(); g4.setCurrentRow(0); [QTest.keyClick(g4, Qt.Key.Key_Down) for _ in range(12)]; app.processEvents(); print("arrow keys still scroll the grid:", g4.verticalScrollBar().value() > 0)
for x in (g, g2, g3, g4): x.close()
print("closed")
