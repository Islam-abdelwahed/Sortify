"""Drawn pictures only: the sort reads the folder itself, or with the switch on, the folders under it too."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, scan
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
d, out = tmp / "Trip", tmp / "Out"; (d / "day 1").mkdir(parents=True); (d / "day 2" / "night").mkdir(parents=True); out.mkdir()
Image.new("RGB", (80, 60), (200, 100, 150)).save(d / "TOP.jpg")
for i in range(3): Image.new("RGB", (80, 60), (30 * i, 100, 150)).save(d / "day 1" / f"A{i}.jpg")
for i in range(2): Image.new("RGB", (80, 60), (30 * i, 40, 150)).save(d / "day 2" / "night" / f"B{i}.jpg")
(d / "_sortify_log").mkdir(); Image.new("RGB", (80, 60), (1, 2, 3)).save(d / "_sortify_log" / "OLD.jpg")  # the program's own folder is never read
def settle(s):
    t = time.time()
    while time.time() - t < 90:
        app.processEvents(); time.sleep(0.01)
        if not (s.task and s.task.isRunning()) and s.plan_job is None and s.step != 2: break
    for _ in range(5): app.processEvents()
def names(s): return sorted(it.asset.primary.path.name for it in s.items)
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents(); s = w.sort_page
w.open_fresh("sort"); s.src.setText(str(d)); s.dst.setText(str(out)); app.processEvents()
check("the switch is there, off at first, like the folder itself only", isinstance(s.chk_sub, ui.Toggle) and not s.chk_sub.isChecked())
s.b_next.click(); settle(s); s.b_analyze.click(); settle(s)
check("off: only the photo in the folder itself", names(s) == ["TOP.jpg"], names(s))
s.go(0); s.chk_sub.setChecked(True); app.processEvents()
check("the switch is remembered", (SET.get("sort_answers") or {}).get("sub") is True)
s.b_next.click(); settle(s); s.b_analyze.click(); settle(s)
check("on: analysing again reads the folders under it too", s.analyzed_sub and len(s.items) == 6, names(s))
check("the photos of the folders under it, and not the program's own folder", names(s) == ["A0.jpg", "A1.jpg", "A2.jpg", "B0.jpg", "B1.jpg", "TOP.jpg"], names(s))
s.go(0); s.chk_sub.setChecked(False); s.b_next.click(); settle(s); s.b_analyze.click(); settle(s)
check("off again: back to the folder itself", names(s) == ["TOP.jpg"], names(s))
w.close()
# a folder whose photos are all inside: off says why and what to do, on finds them
empty = tmp / "Only inside"; (empty / "in").mkdir(parents=True); Image.new("RGB", (80, 60), (9, 9, 9)).save(empty / "in" / "C.jpg")
w2 = A.MainWindow(); w2.resize(1180, 720); w2.show(); w2.open_fresh("sort"); s = w2.sort_page
s.chk_sub.setChecked(False); s.src.setText(str(empty)); s.dst.setText(str(tmp / "Out2")); s.b_next.click(); settle(s); s.b_analyze.click(); settle(s)
check("off, photos only inside: stays on the folder step and names the switch", s.step == 0 and lang.T("وكل الفولدرات اللي تحته") in s.src_err.text(), s.src_err.text())
s.chk_sub.setChecked(True); s.b_next.click(); settle(s); s.b_analyze.click(); settle(s)
check("on: the photo inside is found", names(s) == ["C.jpg"], names(s))
w2.close()
import shutil; shutil.rmtree(tmp, ignore_errors=True); print("closed")
sys.exit(1 if wrong else 0)
