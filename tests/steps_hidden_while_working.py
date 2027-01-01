"""No photos: the steps bar hides while a page is working and comes back after."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents()
for key, page in (("sort", w.sort_page), ("clean", w.clean_page), ("import", w.import_page), ("backup", w.backup_page)):
    w.open_fresh(key); page.go(min(1, len(page.pages) - 1)); app.processEvents(); before = page.steps.isVisible()
    page.set_busy(True); app.processEvents(); during = page.steps.isVisible()
    page.set_busy(False); app.processEvents(); after = page.steps.isVisible(); back_at = page.step
    print(f"{key}: steps shown before: {before} | while working: {during} | after (stopped or failed): {after} | still on step {back_at}")
    w.top.setEnabled(True)
w.open_fresh("sort"); w.sort_page.go(1); w.sort_page.set_busy(True); w.sort_page.set_busy(False); w.sort_page.go(2); app.processEvents()
print("sort: on the result the steps stay hidden:", not w.sort_page.steps.isVisible(), "| and busy on the result (apply) then done keeps them hidden:", (w.sort_page.set_busy(True), w.sort_page.set_busy(False), app.processEvents(), not w.sort_page.steps.isVisible())[3])
w.sort_page.go(1); app.processEvents(); print("sort: back to settings shows them:", w.sort_page.steps.isVisible())
w.close(); print("closed")
