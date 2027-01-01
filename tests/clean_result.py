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
rep = c.report; print(lang.current, "analysed: duplicate groups:", len(rep.dupes), "| on the result step:", c.step == 2)
print("result: title and steps hidden:", not c.head.isVisible() and not c.steps.isVisible())
g = c.flat; photos = lambda: [g.item(i) for i in range(g.count()) if not g.item(i).data(ui.photo_grid.FILLER)]; P = lambda n: photos()[n]; print("the grid is the shared photo grid:", type(g).__name__ == "PhotoGrid" and g.isVisible(), "| all", len(rep.dupes), "groups in it at once (no pages):", g.photo_count() == sum(len(x.shots) for x in rep.dupes), g.photo_count())
res = c.flow.currentWidget(); print("no tick boxes, no scroll page, no buttons but the main one and its arrow:", not res.findChildren(QCheckBox) and not res.findChildren(QScrollArea), [b.text() for b in res.findChildren(QPushButton) if b.isVisible()])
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
from pages import clean as page
ID = Qt.ItemDataRole.UserRole; G = len(rep.dupes)
def wait_move(before):
    t = time.time()
    while time.time() - t < 60:
        app.processEvents(); time.sleep(0.02)
        if c.task is not None and not c.task.isRunning() and len(list(d.rglob("*.jpg"))) >= 0 and len(list(d.glob("*.jpg"))) < before: break
    for _ in range(10): app.processEvents(); time.sleep(0.02)
def section(key):
    c.cats.setCurrentRow([i for i in range(c.cats.count()) if c.cats.item(i).data(ID) == key][0]); app.processEvents()
sel = lambda: [it for it in photos() if it.isSelected()]
is_best = lambda it: "★" in it.text()
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
c.suggest_again(); app.processEvents()  # the row checks above selected everything and cleared it
w.grab().save(str(out / f"{lang.current}_cleanres.png"))

# ---- the program's suggestion is selected, and the words say what the button does
check("no picture says Stays any more; the best has a star", all(lang.T("هتفضل") not in it.text() for it in photos()) and sum(map(is_best, photos())) == G)
check("remove mode at the start", c.b_move.value() == page.REMOVE and c.b_move.text() == lang.T("انقل المحدد للمراجعة"))
check("the copies are selected, the best of each group is not", len(sel()) == G and not any(is_best(it) for it in sel()))
check("the line counts this section only", c.total.text() == lang.T("هيتنقل من القسم ده: {0} صورة/فيديو ({1} ملف) — {2}، وهيفضل {3}").format(G, G, page.mb(sum(s.total_bytes for s in c.going())), G), c.total.text())
check("the arrow offers the two ways", [a.text() for a in c.b_move.menu.actions()] == [lang.T("مسح: المحدد هو اللي يتنقل للمراجعة"), lang.T("إنقاذ: المحدد يفضل، وباقي القسم يتنقل")])

# ---- selecting is deciding
first, second = P(0), P(1); second.setSelected(False); app.processEvents()
check("clear one copy: one fewer goes", len(c.going()) == G - 1 and str(G - 1) in c.total.text())
going = {id(s) for s in c.going()}
c.b_move.set(page.RESCUE); app.processEvents()
check("rescue mode: the button says so", c.b_move.text() == lang.T("سيب المحدد وانقل الباقي للمراجعة"))
check("rescue mode: now the ones that stay are selected (the bests and the copy I kept)", len(sel()) == G + 1 and second.isSelected() and first.isSelected())
check("switching the mode did not change what goes", {id(s) for s in c.going()} == going)
P(3).setSelected(True); app.processEvents(); check("rescue: select another copy and it is saved", len(c.going()) == G - 2)
c.b_move.set(page.REMOVE); app.processEvents(); check("back to remove: same decisions, selected the other way", len(sel()) == G - 2 and not second.isSelected() and not P(3).isSelected())

# ---- each section keeps its own decisions
section(clean.DARK); check("another section in the same grid, its one photo selected to go", g.photo_count() == 1 and len(sel()) == 1 and len(c.going()) == 1, c.total.text())
section(clean.DUPES); check("back on duplicates: what I selected is still there", len(sel()) == G - 2 and not P(1).isSelected())
g.clearSelection(); app.processEvents(); check("nothing selected in remove mode: nothing to move, button off", not c.going() and not c.b_move.isEnabled())
def menu_for(rows):
    m = QMenu(); own = c.flat_menu(m, P(rows[0])); return {a.text(): f for a, f in own.items()}
c.suggest_again(); app.processEvents(); picked = [it.isSelected() for it in photos()]
acts = menu_for([1]); check("menu on a copy", list(acts) == [lang.T("خلي دي هي الأفضل في مجموعتها"), lang.T("رجّع اقتراح البرنامج في القسم ده")], list(acts))
acts = menu_for([0]); check("menu on the best one: only the way back to the suggestion", list(acts) == [lang.T("رجّع اقتراح البرنامج في القسم ده")])
check("the menu is about the photo under the mouse: the selection was not touched", [it.isSelected() for it in photos()] == picked)
g.clearSelection(); P(0).setSelected(True); app.processEvents(); acts[lang.T("رجّع اقتراح البرنامج في القسم ده")](); app.processEvents(); check("the suggestion is selected again", len(sel()) == G and not any(is_best(it) for it in sel()))
P(5).setSelected(False); app.processEvents()  # keep both photos of the third group
old_best = c.by_id[P(0).data(ID)].path.name; acts = menu_for([1]); acts[lang.T("خلي دي هي الأفضل في مجموعتها")](); app.processEvents(); g.pad_rows()
check("make this the best: the star moved to it, the other one goes, the rest as I left it", c.by_id[P(0).data(ID)].path.name != old_best and is_best(P(0)) and not P(0).isSelected() and P(1).isSelected() and not P(5).isSelected() and len(c.going()) == G - 1)
P(5).setSelected(True); app.processEvents()
check("rows are still one per group after that", rows_ok())
check("the counter of selected photos shows, as everywhere", g.count_tag.isVisible(), g.count_tag.text())

# ---- the button moves from the section in view only
asked = []; QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), QMessageBox.StandardButton.Yes)[1])
before = len(list(d.glob("*.jpg"))); c.b_move.main.click(); wait_move(before); moved = before - len(list(d.glob("*.jpg")))
check("moved the duplicates' copies only", moved == G and (d / "dark.jpg").exists(), f"{moved} of {before}")
check("asked first, naming the section and how many stay", len(asked) == 1 and dict(page.CATEGORIES)[clean.DUPES] in asked[0])
check("still on the result, no title or steps, the move reported", c.step == 2 and c.flow.currentWidget() is c.pages[-1] and not c.steps.isVisible() and bool(c.status.text()))
check("duplicates section is empty now, the dark one still has its photo", g.photo_count() == 0 and not c.b_move.isEnabled() and len(c.report.dark) == 1 and len(c.shots) == G + 1)
review = d / clean.REVIEW_DIR; check("they are in the review folder under that section", sum(1 for _ in review.rglob("*.jpg")) == G and len([x for x in review.iterdir() if x.is_dir() and not x.name.startswith("_")]) <= 2)

# ---- rescue mode moves what is not selected
section(clean.DARK); c.b_move.set(page.RESCUE); app.processEvents()
check("rescue on a plain section: nothing selected, all of it goes", not sel() and len(c.going()) == 1)
P(0).setSelected(True); app.processEvents(); check("select it to rescue it: nothing goes, button off", not c.going() and not c.b_move.isEnabled())
g.clearSelection(); app.processEvents(); before = len(list(d.glob("*.jpg"))); c.b_move.main.click(); wait_move(before)
check("rescue with nothing selected moved the section", not (d / "dark.jpg").exists() and len(list(d.glob("*.jpg"))) == G)
w.close(); print("closed"); sys.exit(1 if wrong else 0)
