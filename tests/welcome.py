"""No photos at all: the welcome window in each licence state. argv[1] = folder for pictures of it."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang
import ui
saved = {}
ui.store.save_setting = lambda k, v: saved.__setitem__(k, v); ui.store.load_settings = lambda: dict(saved)
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
import licence as L
L.FILE = tmp / "l.json"; L.due = lambda: False
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A; from pages import welcome
def spin():
    for _ in range(5): app.processEvents()
def window():
    w = A.MainWindow(); w.resize(1180, 760); w.show(); spin(); return w
# licensing off: never opens
L.enabled = lambda: False; w = window(); print("no licence server: no window:", w.__dict__.get("welcome_box") is None, "| nothing saved:", saved == {}); w.close()
L.enabled = lambda: True
# first run, server not heard yet
L.state = lambda: L.State(plan=L.FREE, known=False); w = window(); b = w.welcome_box
print("first run: opens:", b is not None and b.isVisible(), "| marked seen:", saved.get("welcomed") is True, "| main button:", b.b_main.text(), "| other:", b.b_other.text())
b.grab().save(str(out / f"{lang.current}_first.png")); b.b_main.click(); spin(); print("   start: closes:", w.welcome_box is None, "| still on home:", w.pages.currentWidget() is w.home)
w.licence_changed(); spin(); print("   not opened twice:", w.welcome_box is None); w.close()
# trial running, first run
saved.clear(); L.state = lambda: L.State(plan=L.TRIAL, until=time.time() + 6.5 * 86400, known=True); w = window(); b = w.welcome_box
b.grab().save(str(out / f"{lang.current}_trial.png")); b.reject(); spin(); w.grab().save(str(out / f"{lang.current}_home_trial.png")); print("banner on trial:", w.home.banner.isVisible(), "|", w.home.plan_text.text(), "| link:", w.home.b_plan.text()); w.home.b_plan.click(); spin(); print("   link opens the subscription page:", w.pages.currentWidget() is w.page_of["licence"]); w.open("home"); w.greet.__self__.welcome_box = welcome.Welcome(w, w.subscribe); b = w.welcome_box; b.finished.connect(lambda _: setattr(w, "welcome_box", None)); b.open(); b.b_other.click(); spin(); print("trial, 'subscribe now': closes and opens the subscription page:", w.welcome_box is None, w.pages.currentWidget() is w.page_of["licence"])
# the trial ends while the program is used
L.state = lambda: L.State(plan=L.FREE, known=True, ended=L.TRIAL); w.licence_changed(); spin(); b = w.welcome_box
print("trial ended: opens once more:", b is not None, "| main button:", b.b_main.text(), "| other:", b.b_other.text(), "| marked:", saved.get("welcomed_end") is True)
b.grab().save(str(out / f"{lang.current}_ended.png")); print("banner after the trial:", w.home.plan_text.text()); b.b_other.click(); spin(); w.licence_changed(); spin(); print("   free version chosen: closes, not again:", w.welcome_box is None); w.close()
w = window(); print("   next start: no window:", w.welcome_box is None if hasattr(w, "welcome_box") else True); w.close()
# first run long after the trial: one window
saved.clear(); w = window(); b = w.welcome_box; print("first run after the trial: one window, says ended:", b.b_main.text(), "| both marked:", saved.get("welcomed") and saved.get("welcomed_end")); b.reject(); spin(); w.licence_changed(); spin(); print("   not a second one:", w.welcome_box is None); w.close()
# paid
saved.clear(); L.state = lambda: L.State(plan=L.YEARLY, until=time.time() + 200 * 86400, known=True, key="ABCD-EFGH"); w = window(); b = w.welcome_box
print("paid: banner hidden:", w.home.banner.isHidden()); print("paid, first run: one button:", b.b_main.text(), "| other hidden:", b.b_other.isHidden()); b.grab().save(str(out / f"{lang.current}_paid.png")); w.close()
# an offline permit gone stale is not "the trial ended"
saved.clear(); saved["welcomed"] = True; L.state = lambda: L.State(plan=L.FREE, known=True, stale=True); w = window(); print("stale permit: no 'ended' window:", w.__dict__.get("welcome_box") is None); w.close()
print("closed")
