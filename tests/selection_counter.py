import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
import ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
from PySide6.QtWidgets import QApplication, QListWidgetItem, QTreeWidget, QTreeWidgetItem, QAbstractItemView
from PySide6.QtCore import Qt
app = QApplication([]); ui.apply_theme(app, "light")
g = ui.PhotoGrid(); g.resize(600, 300); g.show()
for i in range(200): g.addItem(QListWidgetItem(f"item {i}"))
app.processEvents(); t = g.count_tag
print("nothing selected: hidden:", t.isHidden())
g.item(0).setSelected(True); app.processEvents(); print("one:", t.text(), "| shown:", t.isVisible())
for i in range(1, 5): g.item(i).setSelected(True)
app.processEvents(); at = t.pos(); print("five:", t.text(), "| inside the grid, bottom corner:", g.rect().contains(t.geometry()), t.y() > 200)
g.verticalScrollBar().setValue(g.verticalScrollBar().maximum()); app.processEvents(); print("after scrolling to the end: stays put:", t.pos() == at, "| still shown:", t.isVisible())
g.resize(500, 420); app.processEvents(); print("after resizing: moved to the new corner:", t.y() > 320)
g.selectAll(); app.processEvents(); print("select all:", t.text())
g.clearSelection(); app.processEvents(); print("cleared: hidden:", t.isHidden())
g.item(3).setSelected(True); g.clear(); app.processEvents(); print("list emptied: hidden:", t.isHidden())
tr = QTreeWidget(); tr.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); tr.resize(400, 300); tr.show(); c = ui.SelectionCount(tr, least=2)
rows = [QTreeWidgetItem(tr, [f"row {i}"]) for i in range(6)]
rows[0].setSelected(True); app.processEvents(); print("tree, one row: hidden:", c.isHidden())
rows[1].setSelected(True); rows[2].setSelected(True); app.processEvents(); print("tree, three rows:", c.text(), c.isVisible())
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QEnterEvent
g2 = ui.PhotoGrid(); g2.resize(500, 400); g2.show()
for i in range(8): g2.addItem(QListWidgetItem(f"p{i}"))
for i in range(3): g2.item(i).setSelected(True)
app.processEvents(); t2 = g2.count_tag; plain = t2.text(); w0 = t2.width()
t2.enterEvent(QEnterEvent(QPoint(5, 5), QPoint(5, 5), QPoint(5, 5))); print("under the mouse:", t2.text().startswith("\u2715"), "| wider:", t2.width() > w0, "| still in the corner:", g2.rect().contains(t2.geometry()))
t2.leaveEvent(QEvent(QEvent.Type.Leave)); print("mouse away: cross gone:", t2.text() == plain)
QTest.mouseClick(t2, Qt.MouseButton.LeftButton); app.processEvents(); print("click: selection cleared:", not g2.selectedItems(), "| hidden:", t2.isHidden())
g2.item(1).setSelected(True); app.processEvents(); QTest.mouseClick(t2, Qt.MouseButton.RightButton); app.processEvents(); print("right click leaves it:", len(g2.selectedItems()) == 1)
QTest.mouseClick(c, Qt.MouseButton.LeftButton); app.processEvents(); print("tree: click clears:", not tr.selectedItems())
