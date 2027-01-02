"""Every menu reads in the direction of the language, also on a panel laid out left to right
(the picture grid, the result tree), and no page builds a menu of its own."""
import os, sys, re
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from PySide6.QtWidgets import QApplication, QMenu, QTreeWidget
from PySide6.QtCore import Qt
import lang, ui
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
want = Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight
grid = ui.PhotoGrid(); tree = QTreeWidget(); tree.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
check("the picture grid itself is laid out left to right", grid.layoutDirection() == Qt.LayoutDirection.LeftToRight)
for name, parent in (("the picture grid", grid), ("a left-to-right tree", tree), ("no parent", None)):
    check(f"a menu on {name} reads in the language's direction", ui.menu(parent).layoutDirection() == want)
plain = QMenu(grid); plain.ensurePolished()  # once it is about to show, it takes its panel's direction
check("a plain menu on the grid would not", lang.RTL == (plain.layoutDirection() != want))
check("the two-way button's menu too", ui.SplitButton([("a", "A"), ("b", "B")]).menu.layoutDirection() == want)
# the photo menu: what file_menu opens is one of ours
seen = []
from ui import photo_grid
real = photo_grid.new_menu
def shown(parent=None):  # the menu file_menu asked the kit for, answering at once instead of waiting for a click
    made = real(parent); made.exec = lambda *a: seen.append(made.layoutDirection()) or None
    return made
photo_grid.new_menu = shown
try:
    ui.file_menu(grid, [Path("X:/a.jpg"), Path("X:/b.jpg")], Path("X:/a.jpg"), grid.mapToGlobal(grid.rect().center()), select_all=lambda: None, deselect=lambda: None)
finally:
    photo_grid.new_menu = real
check("the photo menu opens in the language's direction", seen == [want], seen)
root = Path(sys.path[0]); own = []
for path in [*root.glob("*.py"), *(root / "pages").glob("*.py"), *(root / "ui").glob("*.py")]:
    for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if re.search(r"\bQMenu\(", line) and not (path.name == "controls.py" and "made = QMenu(parent)" in line):
            own.append(f"{path.name}:{n}")
check("no page builds a QMenu itself", not own, own)
sys.exit(1 if wrong else 0)
