"""Drawn pictures only: in a grid whose selection is a decision, a click adds or takes one photo and nothing drops the rest."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
from PySide6.QtWidgets import QApplication, QListWidgetItem
from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtTest import QTest
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
opened, menus, deleted = [], [], []
ui.photo_grid.open_file = lambda p: opened.append(Path(p).name)
ui.photo_grid.file_menu = lambda parent, paths, clicked, *a, **k: menus.append(([Path(p).name for p in paths], clicked and Path(clicked).name))
ui.set_delete_handler(lambda panel, paths, after: deleted.append(len(paths)))
def grid(sticky):
    g = ui.PhotoGrid(sticky=sticky); g.setIconSize(QSize(90, 70)); g.setGridSize(QSize(120, 120)); g.resize(760, 520)
    for n in range(12):
        f = tmp / f"p{n}.jpg"
        if not f.exists(): Image.new("RGB", (60, 40), (20 * n, 80, 160)).save(f)
        item = QListWidgetItem(ui.glyph_icon(ui.ICON_PHOTO), f.name); item.setData(Qt.ItemDataRole.UserRole, str(f)); g.addItem(item)
    g.show(); app.processEvents(); return g
at = lambda g, n: g.visualItemRect(g.item(n)).center()
sel = lambda g: sorted(i for i in range(g.count()) if g.item(i).isSelected())
L, R = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
def start(g):
    g.clearSelection(); [g.item(n).setSelected(True) for n in (1, 3, 5)]; app.processEvents()

g = grid(True); vp = g.viewport(); start(g)
QTest.mouseClick(vp, L, pos=at(g, 7)); check("click a photo: it is added, the rest stay", sel(g) == [1, 3, 5, 7], sel(g))
QTest.mouseClick(vp, L, pos=at(g, 3)); check("click a selected photo: only it is taken", sel(g) == [1, 5, 7], sel(g))
QTest.mouseDClick(vp, L, pos=at(g, 2)) if False else (QTest.mouseClick(vp, L, pos=at(g, 2)), QTest.mouseDClick(vp, L, pos=at(g, 2)), QTest.mouseRelease(vp, L, pos=at(g, 2)))
check("double click: the photo opens and the selection is as it was", opened == ["p2.jpg"] and sel(g) == [1, 5, 7], f"{opened} {sel(g)}")
QTest.mouseClick(vp, R, pos=at(g, 9)); g._menu(at(g, 9))
check("right click: nothing selected or dropped, the menu is about that photo only", sel(g) == [1, 5, 7] and menus[-1] == (["p9.jpg"], "p9.jpg"), menus[-1])
empty = QPoint(vp.width() - 8, vp.height() - 8)
QTest.mouseClick(vp, L, pos=empty); check("click on empty space: nothing dropped", sel(g) == [1, 5, 7], sel(g))
g.setCurrentItem(g.item(0), __import__("PySide6.QtCore", fromlist=["QItemSelectionModel"]).QItemSelectionModel.SelectionFlag.NoUpdate); g.setFocus()
QTest.keyClick(g, Qt.Key.Key_Right); QTest.keyClick(g, Qt.Key.Key_Down); check("arrow keys: nothing dropped", sel(g) == [1, 5, 7], sel(g))
QTest.keyClick(g, Qt.Key.Key_Delete); check("Del does not delete the selected photos here", not deleted)
# a box dragged from the empty space under the photos, up over the last row
last = g.visualItemRect(g.item(g.count() - 1)); a = QPoint(last.right() + 40, last.bottom() + 30)
if a.y() > vp.height() - 4: a = QPoint(last.right() + 40, last.center().y())
before = sel(g); row = [i for i in range(g.count()) if g.visualItemRect(g.item(i)).top() == last.top()]
QTest.mousePress(vp, L, pos=a)
for step in range(1, 9):
    QTest.mouseMove(vp, QPoint(a.x() - (a.x() - g.visualItemRect(g.item(row[0])).center().x()) * step // 8, a.y() - (a.y() - last.center().y()) * step // 8)); app.processEvents()
QTest.mouseRelease(vp, L, pos=g.visualItemRect(g.item(row[0])).center()); app.processEvents()
check("a dragged box adds to what was selected", set(before) <= set(sel(g)) and set(row) <= set(sel(g)) and len(sel(g)) > len(before), f"{before} -> {sel(g)} (row {row})")
QTest.keyClick(g, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier); check("Ctrl+A still selects everything", len(sel(g)) == 12)
QTest.keyClick(g, Qt.Key.Key_Escape); check("Esc still clears", sel(g) == [])
g.close()

g = grid(False); vp = g.viewport(); start(g)
QTest.mouseClick(vp, L, pos=at(g, 7)); check("the other grids are as before: a click selects that photo alone", sel(g) == [7], sel(g))
start(g); QTest.mouseClick(vp, L, pos=at(g, 7), modifier=Qt.KeyboardModifier.ControlModifier) if False else QTest.mouseClick(vp, L, Qt.KeyboardModifier.ControlModifier, at(g, 7)); check("   Ctrl+click adds", sel(g) == [1, 3, 5, 7], sel(g))
g._menu(at(g, 9)); check("   right click picks the photo", sel(g) == [9] and menus[-1] == (["p9.jpg"], "p9.jpg"))
start(g); g.setFocus(); QTest.keyClick(g, Qt.Key.Key_Delete); check("   Del deletes the selected", deleted == [3], deleted)
g.close()

# a list of faces (not photos) made sticky the same way
from PySide6.QtWidgets import QListWidget
h = ui.HintList(); h.setViewMode(QListWidget.ViewMode.IconMode); h.setIconSize(QSize(90, 70)); h.setGridSize(QSize(120, 120)); h.setMovement(QListWidget.Movement.Static); h.resize(760, 400)
tag = ui.selectable(h, sticky=True)
for n in range(8): h.addItem(QListWidgetItem(ui.glyph_icon(ui.ICON_FACES), f"face {n}"))
h.show(); app.processEvents(); named = []; h.itemDoubleClicked.connect(lambda it: named.append(it.text()))
QTest.mouseClick(h.viewport(), L, pos=at(h, 1)); QTest.mouseClick(h.viewport(), L, pos=at(h, 4)); check("faces: each click adds a face", sel(h) == [1, 4] and tag.isVisible(), sel(h))
QTest.mouseClick(h.viewport(), L, pos=at(h, 1)); check("faces: a click on a chosen face takes it", sel(h) == [4], sel(h))
QTest.mouseClick(h.viewport(), L, pos=at(h, 6)); QTest.mouseDClick(h.viewport(), L, pos=at(h, 6)); QTest.mouseRelease(h.viewport(), L, pos=at(h, 6))
check("faces: a double click (to name) does not choose the face", named == ["face 6"] and sel(h) == [4], f"{named} {sel(h)}")
h.setFocus(); QTest.keyClick(h, Qt.Key.Key_Escape); check("faces: Esc clears", sel(h) == [])
h.close(); sys.exit(1 if wrong else 0)
