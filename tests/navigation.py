"""No photos: the back button in the top bar, the page trail, and pages starting afresh from home."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents()
back = lambda: (w.top.b_back.click(), app.processEvents())
tile = lambda k: (w.home.tiles[k].clicked.emit(), app.processEvents())
icon = lambda k: (w.top.icons[k][0].click(), app.processEvents())
print("home: no back button:", w.top.b_back.isHidden())
tile("sort"); print("sort from home: step", w.sort_page.step, "| back shown:", w.top.b_back.isVisible()); w.grab().save(str(out / f"{lang.current}_top.png"))
w.sort_page.go(1); icon("settings"); print("to settings from step 2: shown:", w.shown, "| trail:", w.trail)
back(); print("back: sort again, still on step:", w.shown, w.sort_page.step)
back(); print("back: one step back in the page:", w.shown, w.sort_page.step)
back(); print("back from the first step: home:", w.shown, "| trail empty:", w.trail == [])
tile("sort"); w.sort_page.go(2); w.top.b_home.click(); app.processEvents(); tile("sort"); print("left on the result, opened again from home: starts at step", w.sort_page.step)
tile("clean"); w.clean_page.go(1); icon("trash"); icon("people"); back(); print("clean -> trash -> people, back:", w.shown); back(); print("   back:", w.shown, "step", w.clean_page.step); back(); back(); print("   back, back:", w.shown)
tile("clean"); print("clean from home starts at step", w.clean_page.step)
for k in ("import", "backup"):
    tile(k); p = w.page_of[k]; p.go(1); back(); print(f"{k}: back from step 2 -> step", p.step, "| then:", (back(), w.shown)[1])
tile("find"); print("find from home: folder step:", w.find_page.step == 0); w.find_page.go(1); icon("settings"); back(); print("find -> settings -> back: still on its result step:", w.find_page.step == 1); back(); print("   back: its folder step:", w.shown == "find" and w.find_page.step == 0); back(); print("   back: home:", w.shown); tile("find")
for k in ("people", "trash", "licence", "settings"):
    icon(k)
print("small pages one after another: trail:", w.trail, "| icon pressed twice does not grow it:", (icon("settings"), len(w.trail))[1])
back(); back(); back(); back(); print("back x4:", w.shown)
# a page in the middle of a job is not restarted or stepped back
class Running:
    def isRunning(self): return True
tile("import"); w.import_page.go(1); w.import_page.task = Running(); back(); print("job running: back leaves the page, its step stays:", w.shown, w.import_page.step); tile("import"); print("   opened from home while running: step stays:", w.import_page.step); w.import_page.task = None
gone = [n for n in ("b_back1", "b_back2") if hasattr(w, n)]; print("bottom back buttons gone:", gone == [])
w.close(); print("closed")
