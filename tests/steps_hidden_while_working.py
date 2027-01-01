"""No photos: the steps bar hides while a page is working and comes back after."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui_theme as ui
ui.save_setting = lambda k, v: None; ui.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents()
for key, page in (("sort", w.sort), ("clean", w.clean_tab), ("import", w.import_tab), ("backup", w.backup_tab)):
    w.open_fresh(key); page.go(min(1, len(page.pages) - 1)); app.processEvents(); before = page.steps.isVisible()
    page.set_busy(True); app.processEvents(); during = page.steps.isVisible()
    page.set_busy(False); app.processEvents(); after = page.steps.isVisible(); back_at = page.step
    print(f"{key}: steps shown before: {before} | while working: {during} | after (stopped or failed): {after} | still on step {back_at}")
    w.top.setEnabled(True)
w.open_fresh("sort"); w.sort.go(1); w.sort.set_busy(True); w.sort.set_busy(False); w.sort.go(2); app.processEvents()
print("sort: on the result the steps stay hidden:", not w.sort.steps.isVisible(), "| and busy on the result (apply) then done keeps them hidden:", (w.sort.set_busy(True), w.sort.set_busy(False), app.processEvents(), not w.sort.steps.isVisible())[3])
w.sort.go(1); app.processEvents(); print("sort: back to settings shows them:", w.sort.steps.isVisible())
w.close(); print("closed")
