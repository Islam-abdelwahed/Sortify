"""The pages that work in steps are built from the same parts: nothing of their own where a shared part exists.
Ends with an error when one of them differs, so a page cannot drift from the others unnoticed."""
import sys, os, re, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QListWidget, QListView, QPushButton
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
from pages.steps_page import StepsPage
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents()
wrong = []
def check(page, what, ok):
    if not ok: wrong.append(f"{page}: {what}")
stepped = {key: page for key, page in w.page_of.items() if isinstance(page, StepsPage)}
print("pages with steps:", sorted(stepped))
check("window", "sort, clean, find and import all work in steps", {"sort", "clean", "find", "import"} <= set(stepped))
SHARED = ("run_task", "set_busy", "set_pages", "new_step", "working", "stop_button")
for key, page in stepped.items():
    own = [name for name in ("run_task", "set_busy", "set_pages", "new_step", "working") if name in type(page).__dict__]
    check(key, f"does not redo the shared machinery {own}", not own)
    for n, body in enumerate(page.pages):
        m = body.layout().contentsMargins()
        check(key, f"step {n + 1} is built with new_step()", body.objectName() == "plain" and (m.left(), m.top(), m.right(), m.bottom()) == (0, 6, 0, 0))
        rows = [r for r in body.findChildren(QHBoxLayout) if r.objectName() == "bottomRow"]
        check(key, f"step {n + 1} has the shared bottom row", len(rows) >= 1)
        for row in rows:
            first = row.itemAt(0).widget()
            kind = getattr(first, "main", first).property("kind")
            check(key, f"step {n + 1}: the bottom row starts with the main button (found {kind!r})", kind in ("primary", "go"))
        mains = [b for b in body.findChildren(QPushButton) if b.property("kind") in ("primary", "go") and b.property("part") not in ("arrowL", "arrowR")]
        check(key, f"step {n + 1} has main buttons only in its bottom row or a card of its own way ({len(mains)})", 1 <= len(mains) <= 2)
        for lst in body.findChildren(QListWidget):
            if lst.viewMode() == QListView.ViewMode.IconMode:
                check(key, f"step {n + 1}: a picture grid that is not the shared one", isinstance(lst, ui.HintList))
        for box in body.findChildren(QCheckBox):
            check(key, f"step {n + 1}: a tick box that is not the shared switch ({box.text()[:20]})", isinstance(box, ui.Toggle))
    page.go(0); app.processEvents()
    check(key, "first step shows the title and the steps", page.head.isVisibleTo(page) and page.steps.isVisibleTo(page))
    page.set_busy(True); app.processEvents()
    check(key, "working: its own screen, steps hidden, stop link shown", page.flow.currentWidget() is page.loading and not page.steps.isVisibleTo(page) and page.b_cancel.isVisibleTo(page))
    page.set_busy(False); app.processEvents()
    check(key, "after working: back on the step, steps shown again", page.flow.currentWidget() is page.pages[0] and page.steps.isVisibleTo(page))
    page.go(page.last); app.processEvents()
    check(key, "the result has the whole page: no title, no steps", not page.head.isVisibleTo(page) and not page.steps.isVisibleTo(page))
    page.set_busy(True); page.set_busy(False); app.processEvents()
    check(key, "the result still shows no steps after a job", not page.steps.isVisibleTo(page))
    page.go(0)
inline = [f"{p.name}:{n}" for p in sorted(Path("pages").glob("*.py")) for n, line in enumerate(p.read_text("utf-8").splitlines(), 1) if "setStyleSheet(" in line]
check("pages", f"no styling written inside a page {inline}", not inline)
w.close()
print("\n".join(wrong) if wrong else "all alike")
sys.exit(1 if wrong else 0)
