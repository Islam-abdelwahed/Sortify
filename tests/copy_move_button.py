"""No photos: the copy/move button with its arrow on the sort and import pages."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui
saved = {}; ui.store.save_setting = lambda k, v: saved.__setitem__(k, v); ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents()
w.open_fresh("sort"); b = w.sort_page.b_apply
print(lang.current, "sort: the button says the question's answer:", b.value() == w.sort_page.q_mode.value(), repr(b.text()), "| not the bare word it had:", b.text() not in ("تنفيذ", "Apply", "Run"))
w.sort_page.go(2); app.processEvents(); print("   on the result: arrow shown beside it:", b.arrow.isVisible() and b.main.isVisible())
other = "copy" if b.value() == "move" else "move"; replans = []; w.sort_page.replan = lambda *a, **k: replans.append(1)
b.acts[other].trigger(); app.processEvents(); print("   arrow menu ->", other + ":", "button:", b.value() == other, repr(b.text()), "| the question follows:", w.sort_page.q_mode.value() == other, "| answer saved:", "sort_answers" in saved, "| plan not built again:", not replans)
w.grab().save(str(out / f"{lang.current}_sort.png"))
first = "move" if other == "copy" else "copy"; w.sort_page.go(1); app.processEvents(); print("   settings step: the how question is gone:", not w.sort_page.q_mode.isVisible(), "| the other questions still there:", w.sort_page.q_dates.isVisible() and w.sort_page.q_videos.isVisible())
w.sort_page.q_decide.seg.buttons[[k for k in w.sort_page.q_decide.seg.buttons if k != w.sort_page.q_decide.value()][0]].click(); app.processEvents(); print("   after switching who decides: still gone:", not w.sort_page.q_mode.isVisible()); w.sort_page.q_decide.seg.buttons[[k for k in w.sort_page.q_decide.seg.buttons if k != w.sort_page.q_decide.value()][0]].click(); app.processEvents()
w.sort_page.go(2); b.acts[first].trigger(); app.processEvents(); print("   back to", first, "from the arrow:", b.value() == first and w.sort_page.q_mode.value() == first, repr(b.text()))
seen = []; w.sort_page.apply = lambda: seen.append(w.sort_page.q_mode.value()); b.clicked.disconnect(); b.clicked.connect(lambda: w.sort_page.apply()); b.setEnabled(True); b.main.click(); print("   pressing it runs with that mode:", seen == [first])
# import
t = w.import_page; w.open_fresh("import"); t.go(1); s = t.b_start
for apple in (True, False):
    t.apple = apple; t.q_mode.seg.set("copy"); s.set_switchable(apple); t.mode_changed(); app.processEvents()
    print(f"import, {'iPhone' if apple else 'other phone'}: arrow shown: {s.arrow.isVisible()} (wanted {apple}) | says copy:", s.value() == "copy", repr(s.text()))
    if apple:
        s.acts["move"].trigger(); app.processEvents(); print("   arrow -> move: button:", repr(s.text()), "| question follows:", t.q_mode.value() == "move", "| warning shown:", t.move_warn.isVisible()); w.grab().save(str(out / f"{lang.current}_import.png"))
        print("   the question card is gone:", not t.q_mode.isVisible()); s.acts["copy"].trigger(); app.processEvents(); print("   arrow -> copy again:", s.value() == "copy" and t.q_mode.value() == "copy", repr(s.text()), "| warning gone:", not t.move_warn.isVisible())
    else:
        w.grab().save(str(out / f"{lang.current}_import_plain.png"))
w.close(); print("closed")
