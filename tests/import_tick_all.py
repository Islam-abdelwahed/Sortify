"""Made-up months only: one link ticks every month of the import page, and clears them once all are ticked."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
from PySide6.QtWidgets import QApplication, QListWidgetItem, QPushButton
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
from pages.phone_import import ImportPage
p = ImportPage(); p.resize(1000, 700); p.show(); p.go(1); app.processEvents()
wrong = []
def check(what, ok):
    print(what + ":", ok)
    if not ok: wrong.append(what)
T = lang.T
p.update_count(); check("no months: the link is hidden", not p.b_all.isVisible())
for n in range(5):
    item = QListWidgetItem(f"2024-{n + 1:02}"); item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(Qt.CheckState.Unchecked); p.months.addItem(item)
ticked = lambda: sum(p.months.item(i).checkState() == Qt.CheckState.Checked for i in range(p.months.count()))
p.update_count(); app.processEvents(); check("none ticked: one link, it says tick all", p.b_all.isVisible() and p.b_all.text() == T("علّم الكل"))
links = [b for b in p.pages[1].findChildren(QPushButton) if b.text() in (T("علّم الكل"), T("شيل الكل"))]
check("only one such link on the step", len(links) == 1)
p.b_all.click(); app.processEvents(); check("click: all 5 ticked, it now says clear all", ticked() == 5 and p.b_all.text() == T("شيل الكل"))
p.months.item(2).setCheckState(Qt.CheckState.Unchecked); app.processEvents(); check("one unticked by hand: it says tick all again", p.b_all.text() == T("علّم الكل"))
p.b_all.click(); app.processEvents(); check("click: the missing one is ticked", ticked() == 5)
p.b_all.click(); app.processEvents(); check("click again: none ticked, it says tick all", ticked() == 0 and p.b_all.text() == T("علّم الكل"))
p.close(); sys.exit(1 if wrong else 0)
