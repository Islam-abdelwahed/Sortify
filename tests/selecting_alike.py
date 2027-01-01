"""No pictures at all: every panel of the program selects the same way, through ui.selectable()."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication, QAbstractItemView, QListWidget, QTreeWidget, QTreeWidgetItem, QListWidgetItem
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents()
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
people_page = next(w.pages.widget(i) for i in range(w.pages.count()) if type(w.pages.widget(i)).__name__ == "PeoplePage")
trash_page = next(w.pages.widget(i) for i in range(w.pages.count()) if type(w.pages.widget(i)).__name__ == "TrashPage")
# panel -> (sticky?, the counter shows from how many)
PANELS = {"sort: the folders tree": (w.sort_page.tree, False, 2), "sort: the photos": (w.sort_page.thumbs, False, 1),
          "clean: the photos": (w.clean_page.flat, True, 1), "find: the faces": (w.find_page.faces_list, True, 1),
          "find: the photos": (w.find_page.photos, False, 1), "people: the faces": (people_page.grid, False, 1),
          "deleted: the photos": (trash_page.grid, False, 1)}
for name, (view, sticky, least) in PANELS.items():
    tags = [t for t in view.findChildren(ui.SelectionCount) if t.view is view]
    check(f"{name}: several can be selected", view.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection)
    check(f"{name}: one counter, from {least}", len(tags) == 1 and tags[0].least == least, len(tags))
    check(f"{name}: Esc and a click on empty space are watched", hasattr(view, "_deselect_watcher"))
    check(f"{name}: sticky is {sticky}", bool(getattr(view, "sticky", False)) == sticky)
    if isinstance(view, QListWidget):
        check(f"{name}: a box can be dragged over it", view.isSelectionRectVisible())
# every panel with pictures or several columns is in the list above: a new one must be added to it
known = {id(v) for v, _, _ in PANELS.values()}
others = [v for v in w.findChildren(QAbstractItemView) if id(v) not in known and (isinstance(v, QTreeWidget) or (isinstance(v, QListWidget) and v.viewMode() == QListWidget.ViewMode.IconMode))]
check("no other tree or grid of pictures is left out", not others, [type(v.parent()).__name__ for v in others])
# the tree: Esc clears, as on a grid
tree = w.sort_page.tree; w.open("sort"); w.sort_page.go(w.sort_page.last); app.processEvents()
for n in range(3): QTreeWidgetItem(tree, [f"folder {n}", "1", "1"]).setData(0, Qt.ItemDataRole.UserRole, f"folder {n}")
tree.topLevelItem(0).setSelected(True); tree.topLevelItem(2).setSelected(True); app.processEvents()
check("tree: two selected, the counter shows", w.sort_page.tree_count.isVisible(), w.sort_page.tree_count.text())
tree.setFocus(); QTest.keyClick(tree, Qt.Key.Key_Escape); app.processEvents(); check("tree: Esc clears", not tree.selectedItems() and not w.sort_page.tree_count.isVisible())
w.close(); sys.exit(1 if wrong else 0)
