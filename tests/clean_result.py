"""Drawn pictures only: the cleaning result on the shared grid - no steps, no pages, no ticks."""
import sys, os, tempfile, time, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan, clean
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.CACHE_FILE = tmp / "faces.json"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"; clean.CACHE_FILE = tmp / "q.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication, QMessageBox, QMenu, QCheckBox, QPushButton, QScrollArea
from PySide6.QtCore import Qt
from PIL import Image
import numpy as np
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
d = tmp / "Dump"; d.mkdir(); N = 70
for i in range(N):
    rng = np.random.default_rng(i); small = rng.integers(0, 255, (48, 64, 3), dtype=np.uint8)
    Image.fromarray(small).resize((1280, 960), Image.NEAREST).save(d / f"IMG_{i:04}.jpg", quality=92)
    shutil.copy2(d / f"IMG_{i:04}.jpg", d / f"IMG_{i:04} (copy).jpg")
Image.new("RGB", (1280, 960), (2, 2, 2)).save(d / "dark.jpg")
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents(); c = w.clean_page
w.open_fresh("clean"); c.folder.setText(str(d)); c.go(1); app.processEvents(); c.b_analyze.click()
t = time.time()
while time.time() - t < 120:
    app.processEvents(); time.sleep(0.02)
    if c.task is not None and not c.task.isRunning() and c.step == 2: break
for _ in range(10): app.processEvents(); time.sleep(0.02)
rep = c.report; print("sections:", {k: len(c.shots_in(k)) for k, _ in __import__("pages.clean", fromlist=["CATEGORIES"]).CATEGORIES}); print(lang.current, "analysed: duplicate groups:", len(rep.dupes), "| on the result step:", c.step == 2)
print("result: title and steps hidden:", not c.head.isVisible() and not c.steps.isVisible())
g = c.flat; photos = lambda: [g.item(i) for i in range(g.count()) if not g.item(i).data(ui.photo_grid.FILLER)]; P = lambda n: photos()[n]; print("the grid is the shared photo grid:", type(g).__name__ == "PhotoGrid" and g.isVisible(), "| all", len(rep.dupes), "groups in it at once (no pages):", g.photo_count() == sum(len(x.shots) for x in rep.dupes), g.photo_count())
res = c.flow.currentWidget(); print("no tick boxes, no scroll page, no buttons but the main one:", not res.findChildren(QCheckBox) and not res.findChildren(QScrollArea), [b.text() for b in res.findChildren(QPushButton) if b.isVisible()])
print("no item has a tick box:", all(g.item(i).data(Qt.ItemDataRole.CheckStateRole) is None for i in range(g.count()) if not g.item(i).data(ui.photo_grid.FILLER)))
def rows_ok():
    app.processEvents(); g.pad_rows(); app.processEvents()
    tops, lefts = {}, set()
    for grp in rep.dupes:
        items = [it for it in photos() if c.by_id[it.data(Qt.ItemDataRole.UserRole)] in grp.shots]
        cw = g.gridSize().width(); ys = {g.visualItemRect(it).top() for it in items}; lefts.add(min(g.visualItemRect(it).center().x() // cw for it in items))
        if len(ys) != 1 or ys & set(tops): return False
        tops[ys.pop()] = 1
    return len(lefts) == 1
print("each group has a row of its own, starting at the same side:", rows_ok(), "| columns:", g._columns, "| empty cells cannot be selected:", (g.selectAll(), len(g.selectedItems()) == g.photo_count(), g.clearSelection())[1])
w.resize(900, 720); app.processEvents(); print("narrower window: still a row each:", rows_ok(), "| columns:", g._columns)
w.resize(1500, 800); app.processEvents(); print("wider window: still a row each:", rows_ok(), "| columns:", g._columns); w.resize(1180, 720); app.processEvents(); g.pad_rows()
first, second = P(0), P(1); print("a group: the one that stays first, says so:", "★" in first.text(), "| its copy says nothing (it will move):", lang.T("هتفضل") not in second.text().splitlines()[-1], "|", second.text().replace("\n", " / ")[:60])
total0 = c.total.text(); moving0 = len(c.selected()); print("marked to move at the start:", moving0, "(one per group:", moving0 >= len(rep.dupes), ")")
w.grab().save(str(out / f"{lang.current}_cleanres.png"))
def menu_for(rows):
    g.clearSelection(); [P(r).setSelected(True) for r in rows]; m = QMenu(); own = c.flat_menu(m, P(rows[0])); return {a.text(): f for a, f in own.items()}
acts = menu_for([1]); print("menu on a copy:", list(acts))
acts[lang.T("سيبها، ما تتنقلش")](); print("leave it: says Stays now:", P(1).text().splitlines()[-1] == lang.T("هتفضل"), "| one fewer to move:", len(c.selected()) == moving0 - 1, "| total line changed:", c.total.text() != total0, "| grid not rebuilt:", P(1) is second)
acts = menu_for([1]); acts[lang.T("انقلها للمراجعة")](); print("move it again:", len(c.selected()) == moving0)
acts = menu_for([0]); print("menu on the best one: no keep-this entry:", lang.T("خلي دي هي اللي تفضل") not in acts, list(acts)[:1])
acts = menu_for([1]); old_best = c.by_id[first.data(A.Qt.ItemDataRole.UserRole)].path.name; acts[lang.T("خلي دي هي اللي تفضل")](); app.processEvents(); new_best = c.by_id[P(0).data(Qt.ItemDataRole.UserRole)].path.name
print("keep this one instead: the group's first is now the other file:", new_best != old_best and "★" in P(0).text(), "| still one to move in it:", len(c.selected()) == moving0)
acts = menu_for([3]); acts[lang.T("شيل العلامات")](); print("clear the section's marks (from the menu):", len(c.selected()) == moving0 - len(rep.dupes), "| every copy says Stays:", all(lang.T("هتفضل") in g.item(i).text() for i in range(g.count()) if not g.item(i).data(ui.photo_grid.FILLER)))
acts = menu_for([3]); acts[lang.T("علّم كل القسم")](); print("mark the whole section:", len(c.selected()) == moving0)
g.clearSelection(); P(1).setSelected(True); P(3).setSelected(True); app.processEvents(); print("selecting works as everywhere: counter shows:", g.count_tag.isVisible(), g.count_tag.text())
c.cats.setCurrentRow([i for i in range(c.cats.count()) if c.cats.item(i).data(Qt.ItemDataRole.UserRole) == clean.DARK][0]); app.processEvents(); print("another section in the same grid:", g.count(), "item(s):", P(0).text().replace("\n", " / ")[:50] if g.count() else "")
before = len(list(d.glob("*.jpg"))); c.b_move.click()
t = time.time()
while time.time() - t < 60:
    app.processEvents(); time.sleep(0.02)
    if c.task is not None and not c.task.isRunning() and len(list(d.glob("*.jpg"))) < before: break
for _ in range(10): app.processEvents(); time.sleep(0.02)
print("main button: moved the marked ones out of the folder:", before - len(list(d.glob("*.jpg"))), "of", before)
w.close(); print("closed")
