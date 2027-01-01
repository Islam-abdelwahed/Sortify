"""Drawn pictures only: the sort analysis reads faces only when an answer uses them, and again when one starts to."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan, scene, vision
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
read = {"faces": 0, "scenes": 0}
def fake_faces(photos, progress=None, cancelled=None):
    read["faces"] += 1; return {p: [] for p in photos}
def fake_scenes(photos, progress=None, cancelled=None):
    read["scenes"] += 1; return {}
faces.detect_many = fake_faces; scene.measure_many = fake_scenes; vision.ready = lambda what="images": True
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
d, out = tmp / "Dump", tmp / "Out"; d.mkdir(); out.mkdir()
for n in range(6): Image.new("RGB", (80, 60), (30 * n, 100, 150)).save(d / f"IMG_2023010{n + 1}_120000.jpg")
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents(); s = w.sort_page
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
def answer(q, key):
    if q.value() != key: q.seg.buttons[key].click(); app.processEvents()
def result():
    s.b_analyze.click(); t = time.time()
    while time.time() - t < 60:
        app.processEvents(); time.sleep(0.01)
        if s.step == 2 and s.plan_job is None and not (s.task and s.task.isRunning()): break
    for _ in range(5): app.processEvents()
    return s.step == 2
w.open_fresh("sort"); s.src.setText(str(d)); s.dst.setText(str(out)); s.go(1); app.processEvents()
answer(s.q_decide, next(k for k in s.q_decide.seg.buttons if k != "auto"))
for q in (s.q_events, s.q_people, s.q_nature, s.q_selfies, s.q_received): answer(q, "off")
if s.q_buildings.value() == "own": answer(s.q_buildings, "other")
check("every question off: nothing asks for faces or scenery", s.needs() == (False, False), s.needs())
check("the result opens", result())
check("faces were not read, scenery was not looked at", read == {"faces": 0, "scenes": 0}, read)
folders = {Path(i.dest).parts[0] for i in s.items} if hasattr(s.items[0], "dest") else None
check("all six photos are in the plan all the same", len(s.items) == 6)
s.go(1); app.processEvents(); check("same answers again: still nothing read", result() and read["faces"] == 0)
s.go(1); app.processEvents(); answer(s.q_people, "on")
check("split by people turned on: now faces are needed", s.needs()[0])
check("the result reads them, once", result() and read["faces"] == 1, read)
s.go(1); app.processEvents(); check("back and forth: not read a second time", result() and read["faces"] == 1, read)
s.go(1); app.processEvents(); answer(s.q_people, "off"); check("turned off again: what was read is kept, nothing more is read", result() and read["faces"] == 1)
s.go(1); app.processEvents(); answer(s.q_nature, "on")
check("nature turned on: scenery is looked at (with the faces it needs)", result() and read["scenes"] == 1, read)
w.close(); sys.exit(1 if wrong else 0)
